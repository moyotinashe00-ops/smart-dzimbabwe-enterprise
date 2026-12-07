"""
Operator portal (/operator/) — a host's own listings, bookings and money.
Every query is scoped to the logged-in operator.
"""
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.core.files.storage import default_storage
from django.db.models import Count, Q, Sum
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_http_methods, require_POST

from .engines.decentralization import DecentralizationEngine
from .engines.splits import SplitEngine
from django.utils.translation import gettext as _

from .engines import refunds as refund_engine
from .models import (
    AvailabilityBlock,
    LANGUAGE_CHOICES,
    PAYOUT_METHOD_CHOICES_OPERATOR,
    SERVICE_TYPE_CHOICES,
    Booking,
    Destination,
    Operator,
    Payment,
    PayoutBatch,
    PayoutLedger,
    Storefront,
)

portal_login_required = login_required(login_url="operator_login")


def _operator(request):
    op = Operator.objects.select_related("destination").filter(user=request.user).first()
    if op is None:
        raise Http404("No operator profile for this account")
    return op


def _validate(f, kind):
    from .frontend_views import _validate_upload
    return _validate_upload(f, kind)


def operator_portal_home(request):
    if request.user.is_authenticated:
        if Operator.objects.filter(user=request.user).exists():
            return redirect("operator_dashboard_view")
        if request.user.is_superuser:
            return redirect("admin_dashboard")
    return redirect("operator_login")


@require_http_methods(["GET", "POST"])
def operator_login(request):
    next_url = request.POST.get("next") or request.GET.get("next") or ""
    safe_next = next_url if url_has_allowed_host_and_scheme(next_url, {request.get_host()}) else ""

    if request.user.is_authenticated:
        if Operator.objects.filter(user=request.user).exists():
            return redirect(safe_next or "operator_dashboard_view")
        if request.user.is_superuser:
            return redirect(safe_next or "admin_dashboard")

    if request.method == "POST":
        user = authenticate(request, username=request.POST.get("username", ""), password=request.POST.get("password", ""))
        if user is None:
            messages.error(request, "That username and password don't match. Check both and try again.")
        elif Operator.objects.filter(user=user).exists():
            login(request, user)
            return redirect(safe_next or "operator_dashboard_view")
        elif user.is_superuser:
            login(request, user)
            return redirect(safe_next or "admin_dashboard")
        else:
            messages.error(request, "This account isn't linked to a host profile.")
    return render(request, "core/operator_login.html", {"next": safe_next})


def operator_logout(request):
    logout(request)
    messages.success(request, "You're signed out.")
    return redirect("operator_login")


@portal_login_required
def operator_dashboard(request):
    operator = _operator(request)
    today = timezone.localdate()
    storefronts = list(
        operator.storefronts.annotate(
            n_bookings=Count("bookings", filter=Q(bookings__status__in=("confirmed", "completed")), distinct=True),
            n_reviews=Count("reviews", filter=Q(reviews__ai_flagged_spam=False), distinct=True),
        ).order_by("-is_active", "-created_at")
    )
    ledger = PayoutLedger.objects.filter(operator=operator)
    paid_out = ledger.filter(status="paid").aggregate(t=Sum("amount"))["t"] or Decimal("0")
    awaiting = ledger.filter(status__in=("pending", "batched")).aggregate(t=Sum("amount"))["t"] or Decimal("0")
    month_start = today.replace(day=1)
    earned_month = ledger.exclude(status="cancelled").filter(created_at__date__gte=month_start).aggregate(
        t=Sum("amount"))["t"] or Decimal("0")

    upcoming = (
        Booking.objects.filter(operator=operator, status="confirmed", booking_date__gte=today)
        .select_related("storefront").order_by("booking_date")[:6]
    )
    engine = DecentralizationEngine()
    load = engine.load_for(operator.destination)
    split = SplitEngine().quote(Decimal("100.00"), "ecocash", operator)

    return render(request, "core/operator_dashboard.html", {
        "operator": operator,
        "storefronts": storefronts,
        "active_count": sum(1 for s in storefronts if s.is_active),
        "paid_out": paid_out,
        "awaiting": awaiting,
        "earned_month": earned_month,
        "upcoming": upcoming,
        "pending_count": Booking.objects.filter(operator=operator, status="pending").count(),
        "load": load,
        "split": split,
        "nav": "dashboard",
    })


@portal_login_required
def operator_storefronts(request):
    operator = _operator(request)
    storefronts = operator.storefronts.annotate(
        n_bookings=Count("bookings", filter=Q(bookings__status__in=("confirmed", "completed")), distinct=True),
    ).order_by("-is_active", "-created_at")
    return render(request, "core/operator_storefronts.html", {
        "operator": operator, "storefronts": storefronts, "nav": "listings",
    })


@portal_login_required
def edit_storefront(request, pk):
    operator = _operator(request)
    storefront = get_object_or_404(Storefront, pk=pk, operator=operator)

    if request.method == "POST":
        p = request.POST
        errors = []
        title = p.get("title", "").strip()[:150]
        description = p.get("description", "").strip()
        try:
            price = Decimal(p.get("price", "")).quantize(Decimal("0.01"))
            if price <= 0:
                raise InvalidOperation
        except InvalidOperation:
            errors.append("Enter a price greater than zero.")
            price = storefront.price
        if not title:
            errors.append("Give your listing a title.")
        if not description:
            errors.append("Add a description guests can read.")
        files = {
            "image_file": (request.FILES.get("image_file"), "image"),
            "video_file": (request.FILES.get("video_file"), "video"),
            "panorama_file": (request.FILES.get("panorama_file"), "image"),
        }
        gallery = request.FILES.getlist("gallery_files")
        for f, kind in list(files.values()) + [(g, "image") for g in gallery]:
            if f and (err := _validate(f, kind)):
                errors.append(err)
        if errors:
            for e in errors:
                messages.error(request, e)
        else:
            storefront.title = title
            storefront.description = description
            storefront.price = price
            if p.get("service_type") in dict(SERVICE_TYPE_CHOICES):
                storefront.service_type = p["service_type"]
            storefront.highlights = p.get("highlights", "").strip()[:500]
            storefront.duration = p.get("duration", "").strip()[:60]
            try:
                storefront.max_guests = min(50, max(1, int(p.get("max_guests", storefront.max_guests))))
            except ValueError:
                pass
            for field, (f, _kind) in files.items():
                if f:
                    setattr(storefront, field, f)
            if p.get("remove_video") and not files["video_file"][0]:
                storefront.video_file = None
            if gallery:
                paths = [default_storage.save(f"storefronts/gallery/{g.name}", g) for g in gallery[:12]]
                existing = [] if p.get("replace_gallery") else [x.strip() for x in storefront.gallery_files.split(",") if x.strip()]
                storefront.gallery_files = ", ".join((existing + paths)[:16])
            elif p.get("clear_gallery"):
                storefront.gallery_files = ""
            storefront.save()
            messages.success(request, "Changes saved.")
            return redirect("operator_storefronts")

    return render(request, "core/operator_edit_storefront.html", {
        "operator": operator, "storefront": storefront, "service_types": SERVICE_TYPE_CHOICES, "nav": "listings",
        "blocks": storefront.blocks.filter(end_date__gte=timezone.localdate()),
        "today": timezone.localdate(),
    })


@portal_login_required
def delete_storefront(request, pk):
    operator = _operator(request)
    storefront = get_object_or_404(Storefront, pk=pk, operator=operator)
    has_bookings = storefront.bookings.exists()
    if request.method == "POST":
        if has_bookings:
            storefront.is_active = False
            storefront.save(update_fields=["is_active"])
            messages.success(request, "Listing hidden. It has booking history, so it's kept for your records.")
        else:
            storefront.delete()
            messages.success(request, "Listing deleted.")
        return redirect("operator_storefronts")
    return render(request, "core/operator_confirm_delete.html", {
        "operator": operator, "storefront": storefront, "has_bookings": has_bookings, "nav": "listings",
    })


@portal_login_required
@require_POST
def toggle_storefront_active(request, pk):
    operator = _operator(request)
    storefront = get_object_or_404(Storefront, pk=pk, operator=operator)
    storefront.is_active = not storefront.is_active
    storefront.save(update_fields=["is_active"])
    messages.success(request, "Listing published." if storefront.is_active else "Listing paused — guests can't book it.")
    return redirect(request.POST.get("back") or "operator_storefronts")


@portal_login_required
def operator_bookings(request):
    operator = _operator(request)
    bookings = Booking.objects.filter(operator=operator).select_related("storefront", "payment").order_by("-created_at")
    counts = {row["status"]: row["n"] for row in bookings.values("status").annotate(n=Count("id"))}
    status_filter = request.GET.get("status", "")
    if status_filter in ("pending", "confirmed", "completed", "cancelled"):
        bookings = bookings.filter(status=status_filter)
    return render(request, "core/operator_bookings.html", {
        "operator": operator,
        "bookings": bookings[:200],
        "counts": counts,
        "total": sum(counts.values()),
        "status_filter": status_filter,
        "today": timezone.localdate(),
        "nav": "bookings",
    })


@portal_login_required
@require_POST
def complete_booking(request, pk):
    operator = _operator(request)
    booking = get_object_or_404(Booking, pk=pk, operator=operator, status="confirmed")
    booking.status = "completed"
    booking.save(update_fields=["status"])
    messages.success(request, f"{booking.reference} marked as completed.")
    return redirect("operator_bookings")


@portal_login_required
def operator_earnings(request):
    operator = _operator(request)
    payments = Payment.objects.filter(booking__operator=operator, status="success")
    by_listing = (
        payments.values("booking__storefront_id", "booking__storefront__title")
        .annotate(gross=Sum("gross_amount"), fees=Sum("platform_fee"), net=Sum("net_operator_amount"), n=Count("id"))
        .order_by("-net")
    )
    totals = payments.aggregate(gross=Sum("gross_amount"), fees=Sum("platform_fee"), net=Sum("net_operator_amount"))
    ledger = PayoutLedger.objects.filter(operator=operator).select_related("payment__booking__storefront", "batch")
    status_totals = {row["status"]: row["t"] for row in ledger.values("status").annotate(t=Sum("amount"))}
    batches = PayoutBatch.objects.filter(entries__operator=operator).distinct().annotate(
        my_total=Sum("entries__amount", filter=Q(entries__operator=operator)),
        my_count=Count("entries", filter=Q(entries__operator=operator)),
    )
    split = SplitEngine().quote(Decimal("100.00"), "ecocash", operator)
    return render(request, "core/operator_earnings.html", {
        "operator": operator,
        "by_listing": by_listing,
        "totals": totals,
        "paid_out": status_totals.get("paid") or Decimal("0"),
        "awaiting": (status_totals.get("pending") or Decimal("0")) + (status_totals.get("batched") or Decimal("0")),
        "ledger": ledger.order_by("-created_at")[:50],
        "batches": batches,
        "split": split,
        "nav": "earnings",
    })


@portal_login_required
def payout_statement(request, reference):
    operator = _operator(request)
    batch = get_object_or_404(PayoutBatch, reference=reference)
    entries = batch.entries.filter(operator=operator).select_related("payment__booking__storefront")
    if not entries.exists():
        raise Http404("No payouts for you in this batch")
    total = entries.aggregate(t=Sum("amount"))["t"]
    gross = entries.aggregate(t=Sum("payment__gross_amount"))["t"]
    return render(request, "core/payout_statement.html", {
        "operator": operator, "batch": batch, "entries": entries, "total": total, "gross": gross,
        "fees": (gross or 0) - (total or 0), "nav": "earnings",
    })


@portal_login_required
def operator_profile_edit(request):
    operator = _operator(request)
    if request.method == "POST":
        p = request.POST
        full_name = p.get("full_name", "").strip()
        phone = p.get("phone_number", "").strip()
        if not full_name or len("".join(c for c in phone if c.isdigit())) < 9:
            messages.error(request, "Your name and a reachable phone number are required.")
        else:
            operator.full_name = full_name[:255]
            operator.phone_number = phone[:30]
            operator.description = p.get("description", "").strip()[:2000]
            operator.email = p.get("email", "").strip()[:254]
            dest = Destination.objects.filter(slug=p.get("destination", "")).first()
            if dest:
                operator.destination = dest
                operator.location = dest.name
                operator.province = dest.province
            if p.get("payout_method") in dict(PAYOUT_METHOD_CHOICES_OPERATOR):
                operator.payout_method = p["payout_method"]
            operator.payout_number = p.get("payout_number", "").strip()[:30] or operator.payout_number
            if p.get("preferred_language") in dict(LANGUAGE_CHOICES):
                operator.preferred_language = p["preferred_language"]
            pic = request.FILES.get("profile_picture")
            if pic:
                err = _validate(pic, "image")
                if err:
                    messages.error(request, err)
                    pic = None
                else:
                    operator.profile_picture = pic
            operator.save()
            messages.success(request, "Profile saved.")
            return redirect("operator_profile_edit")
    return render(request, "core/operator_profile_edit.html", {
        "operator": operator,
        "destinations": Destination.objects.filter(is_active=True),
        "payout_methods": PAYOUT_METHOD_CHOICES_OPERATOR,
        "languages": LANGUAGE_CHOICES,
        "nav": "profile",
    })


@portal_login_required
@require_POST
def host_cancel_booking(request, pk):
    operator = _operator(request)
    booking = get_object_or_404(Booking, pk=pk, operator=operator)
    reason = request.POST.get("reason", "").strip()[:300]
    if not reason:
        messages.error(request, _("Tell the guest why you're cancelling."))
        return redirect("operator_bookings")
    try:
        refund = refund_engine.cancel_booking(booking, by="host", reason=reason)
    except ValueError as exc:
        messages.error(request, str(exc))
        return redirect("operator_bookings")
    if refund and refund.amount > 0:
        messages.success(request, _("Booking %(ref)s cancelled. The guest is being refunded %(amt)s in full.")
                         % {"ref": booking.reference, "amt": f"${refund.amount}"})
    else:
        messages.success(request, _("Booking %(ref)s cancelled.") % {"ref": booking.reference})
    return redirect("operator_bookings")


@portal_login_required
@require_POST
def add_block(request, pk):
    from datetime import date
    operator = _operator(request)
    storefront = get_object_or_404(Storefront, pk=pk, operator=operator)
    try:
        start = date.fromisoformat(request.POST.get("start_date", ""))
        end = date.fromisoformat(request.POST.get("end_date", "") or request.POST.get("start_date", ""))
        if end < start:
            start, end = end, start
    except ValueError:
        messages.error(request, _("Choose the first and last date you're unavailable."))
        return redirect("operator_edit_storefront", pk=pk)
    clash = storefront.bookings.filter(status="confirmed", booking_date__range=(start, end)).count()
    AvailabilityBlock.objects.create(storefront=storefront, start_date=start, end_date=end,
                                     note=request.POST.get("note", "")[:120])
    msg = _("Dates blocked. Guests can't book them.")
    if clash:
        msg += " " + _("Note: %(n)s confirmed booking(s) already fall in that range — cancel them from Bookings if needed.") % {"n": clash}
    messages.success(request, msg)
    return redirect(reverse("operator_edit_storefront", args=[pk]) + "#availability")


@portal_login_required
@require_POST
def remove_block(request, pk, block_id):
    operator = _operator(request)
    AvailabilityBlock.objects.filter(pk=block_id, storefront__pk=pk, storefront__operator=operator).delete()
    messages.success(request, _("Dates opened again."))
    return redirect("operator_edit_storefront", pk=pk)
