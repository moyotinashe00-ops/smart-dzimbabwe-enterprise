"""Staff console (/dashboard/...). Superusers only."""
import secrets
from decimal import Decimal

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import user_passes_test
from django.contrib.auth.models import User
from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .engines import refunds as refund_engine
from .engines.decentralization import DecentralizationEngine
from .engines.splits import PayoutService
from .models import (
    PAYOUT_METHOD_CHOICES_OPERATOR, SERVICE_TYPE_CHOICES, Booking, Destination, NotificationLog, Operator,
    PayoutBatch, PayoutLedger, PlatformSettings, Refund, Review, Storefront,
)

staff_required = user_passes_test(lambda u: u.is_active and u.is_superuser, login_url="/operator/login/")


def _style(form):
    """Give Django's default widgets the design-system classes."""
    for f in form.fields.values():
        w = f.widget
        if isinstance(w, forms.CheckboxInput):
            continue
        if isinstance(w, forms.Select):
            w.attrs.setdefault("class", "select")
        elif isinstance(w, forms.Textarea):
            w.attrs.setdefault("class", "textarea")
        else:
            w.attrs.setdefault("class", "input")
    return form


def _page(request, qs, per=25):
    return Paginator(qs, per).get_page(request.GET.get("page"))


def _ctx(nav, **kw):
    return {"portal_admin": True, "nav": nav, **kw}


# ---------------------------------------------------------------- accounts
@staff_required
def accounts(request):
    q = request.GET.get("q", "").strip()
    state = request.GET.get("state", "")
    qs = Operator.objects.select_related("destination", "user").annotate(
        n_listings=Count("storefronts", distinct=True),
        earned=Sum("payouts__amount", filter=Q(payouts__status="paid")),
    ).order_by("-created_at")
    if q:
        qs = qs.filter(Q(full_name__icontains=q) | Q(phone_number__icontains=q) | Q(user__username__icontains=q)
                       | Q(location__icontains=q) | Q(email__icontains=q))
    if state == "active":
        qs = qs.filter(is_active=True)
    elif state == "inactive":
        qs = qs.filter(is_active=False)
    elif state == "unverified":
        qs = qs.filter(is_verified=False, is_active=True)
    staff = User.objects.filter(Q(is_staff=True) | Q(is_superuser=True)).order_by("username")
    return render(request, "core/console/accounts.html", _ctx(
        "accounts", page=_page(request, qs), q=q, state=state, staff=staff,
        counts={"all": Operator.objects.count(), "unverified": Operator.objects.filter(is_verified=False, is_active=True).count(),
                "inactive": Operator.objects.filter(is_active=False).count()}))


class OperatorAdminForm(forms.ModelForm):
    class Meta:
        model = Operator
        fields = ["full_name", "phone_number", "email", "destination", "payout_method", "payout_number",
                  "preferred_language", "is_verified", "is_active"]


@staff_required
def account_detail(request, pk):
    op = get_object_or_404(Operator.objects.select_related("user", "destination"), pk=pk)
    form = _style(OperatorAdminForm(request.POST or None, instance=op))
    if request.method == "POST" and "save" in request.POST and form.is_valid():
        was_verified, was_active = Operator.objects.values_list("is_verified", "is_active").get(pk=pk)
        obj = form.save(commit=False)
        if obj.destination:
            obj.location, obj.province = obj.destination.name, obj.destination.province
        if obj.is_verified and not was_verified:
            obj.verified_at = timezone.now()
        obj.save()
        if was_active and not obj.is_active:
            obj.storefronts.update(is_active=False)
            if obj.user_id:
                User.objects.filter(pk=obj.user_id).update(is_active=False)
        elif obj.is_active and not was_active and obj.user_id:
            User.objects.filter(pk=obj.user_id).update(is_active=True)
        messages.success(request, "Account saved.")
        return redirect("console_account", pk=pk)
    ledger = PayoutLedger.objects.filter(operator=op)
    return render(request, "core/console/account_detail.html", _ctx(
        "accounts", op=op, form=form,
        storefronts=op.storefronts.annotate(n=Count("bookings")).order_by("-created_at"),
        bookings=op.bookings.select_related("storefront").order_by("-created_at")[:10],
        owed=ledger.filter(status__in=("pending", "failed", "batched", "processing")).aggregate(t=Sum("amount"))["t"] or Decimal("0"),
        paid=ledger.filter(status="paid").aggregate(t=Sum("amount"))["t"] or Decimal("0"),
        recent_ledger=ledger.select_related("payment__booking").order_by("-created_at")[:10]))


@staff_required
@require_POST
def account_reset_password(request, pk):
    op = get_object_or_404(Operator, pk=pk)
    if not op.user_id:
        messages.error(request, "This host has no login account.")
        return redirect("console_account", pk=pk)
    temp = "-".join(secrets.token_hex(2) for _ in range(3))
    op.user.set_password(temp)
    op.user.save(update_fields=["password"])
    messages.warning(request, f"Temporary password for {op.user.username}: {temp} — share it with the host by phone. It won't be shown again.")
    return redirect("console_account", pk=pk)


@staff_required
@require_POST
def create_staff(request):
    username = request.POST.get("username", "").strip()
    email = request.POST.get("email", "").strip()
    if not username or User.objects.filter(username__iexact=username).exists():
        messages.error(request, "Choose a username that isn't taken.")
        return redirect("console_accounts")
    temp = "-".join(secrets.token_hex(2) for _ in range(3))
    User.objects.create_user(username=username, email=email, password=temp, is_staff=True, is_superuser=True)
    messages.warning(request, f"Staff account {username} created. Temporary password: {temp} — it won't be shown again.")
    return redirect("console_accounts")


# ---------------------------------------------------------------- listings
@staff_required
def listings(request):
    q = request.GET.get("q", "").strip()
    state = request.GET.get("state", "")
    dest = request.GET.get("destination", "")
    qs = Storefront.objects.select_related("operator", "operator__destination").annotate(
        n_bookings=Count("bookings", filter=Q(bookings__status__in=("confirmed", "completed")), distinct=True),
    ).order_by("-created_at")
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(operator__full_name__icontains=q))
    if dest:
        qs = qs.filter(operator__destination__slug=dest)
    state_filters = {
        "live": Q(is_active=True, is_approved=True, operator__is_active=True),
        "review": Q(is_approved=False),
        "paused": Q(is_active=False),
        "featured": Q(is_featured=True),
        "no_photo": Q(image_file="") | Q(image_file__isnull=True),
    }
    if state in state_filters:
        qs = qs.filter(state_filters[state])
    return render(request, "core/console/listings.html", _ctx(
        "listings", page=_page(request, qs), q=q, state=state, dest=dest,
        destinations=Destination.objects.all(), review_count=Storefront.objects.filter(is_approved=False).count()))


@staff_required
@require_POST
def listing_action(request, pk):
    sf = get_object_or_404(Storefront, pk=pk)
    action = request.POST.get("action")
    if action == "approve":
        sf.is_approved, sf.is_active = True, True
        msg = "Listing approved and live."
    elif action == "reject":
        sf.is_approved = False
        sf.is_active = False
        msg = "Listing hidden from guests."
    elif action == "feature":
        sf.is_featured = not sf.is_featured
        msg = "Featured on the home page." if sf.is_featured else "No longer featured."
    elif action == "toggle":
        sf.is_active = not sf.is_active
        msg = "Listing published." if sf.is_active else "Listing paused."
    else:
        messages.error(request, "Unknown action.")
        return redirect("console_listings")
    sf.save(update_fields=["is_approved", "is_active", "is_featured"])
    messages.success(request, msg)
    return redirect(request.POST.get("back") or "console_listings")


# ---------------------------------------------------------------- bookings
@staff_required
def bookings(request):
    q = request.GET.get("q", "").strip()
    state = request.GET.get("status", "")
    qs = Booking.objects.select_related("storefront__operator__destination", "payment").order_by("-created_at")
    if q:
        qs = qs.filter(Q(reference__icontains=q) | Q(guest_name__icontains=q) | Q(guest_email__icontains=q)
                       | Q(storefront__title__icontains=q))
    if state:
        qs = qs.filter(status=state)
    counts = {r["status"]: r["n"] for r in Booking.objects.values("status").annotate(n=Count("id"))}
    return render(request, "core/console/bookings.html", _ctx("bookings", page=_page(request, qs), q=q, state=state, counts=counts))


@staff_required
@require_POST
def booking_cancel(request, pk):
    booking = get_object_or_404(Booking, pk=pk)
    try:
        refund = refund_engine.cancel_booking(booking, by="admin", reason=request.POST.get("reason", "Cancelled by the platform")[:300])
    except ValueError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, f"{booking.reference} cancelled." + (f" Refund of ${refund.amount} queued." if refund and refund.amount else ""))
    return redirect(request.POST.get("back") or "console_bookings")


# ----------------------------------------------------------------- refunds
@staff_required
def refunds(request):
    state = request.GET.get("status", "")
    qs = Refund.objects.select_related("booking__storefront", "payment").order_by("-created_at")
    if state:
        qs = qs.filter(status=state)
    counts = {r["status"]: r["n"] for r in Refund.objects.values("status").annotate(n=Count("id"))}
    return render(request, "core/console/refunds.html", _ctx("refunds", page=_page(request, qs), state=state, counts=counts,
                                                             total_out=Refund.objects.filter(status="refunded").aggregate(t=Sum("amount"))["t"] or 0))


@staff_required
@require_POST
def refund_action(request, pk):
    refund = get_object_or_404(Refund, pk=pk)
    if request.POST.get("action") == "retry":
        refund.status = "pending"
        refund.save(update_fields=["status"])
        refund = refund_engine.process_refund(refund.pk)
        messages.success(request, f"Refund {refund.get_status_display().lower()}.")
    elif request.POST.get("action") == "mark_sent":
        refund_engine.mark_refund_sent(refund, request.POST.get("reference", ""))
        messages.success(request, "Refund recorded as sent. The guest has been emailed.")
    return redirect("console_refunds")


# ----------------------------------------------------------------- payouts
@staff_required
def payouts(request):
    service = PayoutService()
    failed = PayoutLedger.objects.filter(status="failed").select_related("operator").order_by("-created_at")[:30]
    adjustments = PayoutLedger.objects.filter(kind="adjustment", status="pending").select_related("operator")[:30]
    return render(request, "core/console/payouts.html", _ctx(
        "payouts", pending_rows=list(service.pending_by_operator()), failed=failed, adjustments=adjustments,
        settings_obj=service.settings, min_payout=service.min_payout,
        batches=PayoutBatch.objects.all()[:20],
        paid_total=PayoutLedger.objects.filter(status="paid").aggregate(t=Sum("amount"))["t"] or 0,
        manual_open=PayoutBatch.objects.filter(status__in=("open", "partial")).count()))


@staff_required
@require_POST
def payouts_run(request):
    op_id = request.POST.get("operator_id")
    service = PayoutService()
    if op_id:
        op = get_object_or_404(Operator, pk=op_id)
        PayoutLedger.objects.filter(operator=op, status="failed").update(next_attempt_at=None)
        batch = service.pay_operator(op)
        if batch and batch.status == "paid":
            messages.success(request, f"Sent ${batch.total_amount} to {op.full_name}.")
        elif batch:
            messages.warning(request, f"Queued for manual sending in {batch.reference}.")
        else:
            messages.error(request, f"Nothing sent to {op.full_name} — balance below the minimum or the transfer failed (see Failed).")
    else:
        paid, other = service.run_due()
        messages.success(request, f"Payout run finished: {paid} host(s) paid, {other} waiting or failed.")
    return redirect("console_payouts")


# ------------------------------------------------------------ destinations
class DestinationForm(forms.ModelForm):
    class Meta:
        model = Destination
        fields = ["tier", "daily_capacity", "tagline", "themes", "is_active"]


@staff_required
def destinations(request):
    if request.method == "POST":
        dest = get_object_or_404(Destination, pk=request.POST.get("id"))
        form = DestinationForm(request.POST, instance=dest)
        if form.is_valid():
            form.save()
            messages.success(request, f"{dest.name} updated.")
        else:
            messages.error(request, "Check the values and try again.")
        return redirect("console_destinations")
    report = {l.destination.id: l for l in DecentralizationEngine().report()}
    rows = [(d, report.get(d.id)) for d in Destination.objects.all()]
    return render(request, "core/console/destinations.html", _ctx("destinations", rows=rows))


# ----------------------------------------------------------------- reviews
@staff_required
def reviews(request):
    show = request.GET.get("show", "flagged")
    qs = Review.objects.select_related("storefront").order_by("-created_at")
    if show == "flagged":
        qs = qs.filter(ai_flagged_spam=True)
    if request.method == "POST":
        r = get_object_or_404(Review, pk=request.POST.get("id"))
        if request.POST.get("action") == "publish":
            r.ai_flagged_spam = False
            r.save(update_fields=["ai_flagged_spam"])
            messages.success(request, "Review published.")
        elif request.POST.get("action") == "delete":
            r.delete()
            messages.success(request, "Review deleted.")
        return redirect(f"{request.path}?show={show}")
    return render(request, "core/console/reviews.html", _ctx("reviews", page=_page(request, qs), show=show,
                                                             flagged=Review.objects.filter(ai_flagged_spam=True).count()))


# ---------------------------------------------------------------- settings
PCT_FIELDS = ["commission_hub", "commission_emerging", "commission_remote", "commission_default", "community_levy",
              "fee_card", "fee_ecocash", "fee_onemoney", "fee_innbucks"]


class SettingsForm(forms.ModelForm):
    """Rates are edited as percentages (8 = 8%) and stored as fractions."""

    class Meta:
        model = PlatformSettings
        exclude = ["updated_by"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for f in PCT_FIELDS:
            self.fields[f] = forms.DecimalField(min_value=0, max_value=50, decimal_places=2, max_digits=5,
                                                label=self.fields[f].label)
            if not self.is_bound:
                self.initial[f] = (getattr(self.instance, f) * 100).quantize(Decimal("0.01"))

    def clean(self):
        data = super().clean()
        for f in PCT_FIELDS:
            if data.get(f) is not None:
                data[f] = (data[f] / 100).quantize(Decimal("0.0001"))
        for tier in ("hub", "emerging", "remote", "default"):
            c = data.get(f"commission_{tier}")
            if c is not None and data.get("community_levy") is not None and c + data["community_levy"] >= Decimal("0.5"):
                self.add_error(f"commission_{tier}", "Commission plus levy must leave the host more than half.")
        if data.get("partial_refund_hours") and data.get("full_refund_hours") and data["partial_refund_hours"] > data["full_refund_hours"]:
            self.add_error("partial_refund_hours", "Must be shorter than the full-refund window.")
        return data

    def save(self, commit=True):
        for f in PCT_FIELDS:
            setattr(self.instance, f, self.cleaned_data[f])
        return super().save(commit)


@staff_required
def platform_settings(request):
    obj = PlatformSettings.load()
    obj = PlatformSettings.objects.get(pk=obj.pk)
    form = _style(SettingsForm(request.POST or None, instance=obj))
    if request.method == "POST":
        if form.is_valid():
            s = form.save(commit=False)
            s.updated_by = request.user
            s.save()
            messages.success(request, "Settings saved. They apply immediately.")
            return redirect("console_settings")
        messages.error(request, "Some values need fixing.")
    return render(request, "core/console/settings.html", _ctx("settings", form=form, obj=obj))


@staff_required
def notifications(request):
    qs = NotificationLog.objects.all()
    if request.GET.get("channel") in ("sms", "email"):
        qs = qs.filter(channel=request.GET["channel"])
    return render(request, "core/console/notifications.html", _ctx("notifications", page=_page(request, qs, 40),
                                                                   channel=request.GET.get("channel", "")))
