import csv
import hashlib
import json
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout, password_validation
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.files.storage import default_storage
from django.core.validators import validate_email
from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncDate
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .ai_engine import AIModerationEngine, generate_storefront_from_text, vectorize_text
from .engines.decentralization import DecentralizationEngine
from .engines.splits import PayoutService, SplitEngine
from django.utils.translation import gettext as _

from .engines import refunds as refund_engine
from .models import (
    AvailabilityBlock,
    PlatformSettings,
    Refund,
    LANGUAGE_CHOICES,
    PAYOUT_METHOD_CHOICES_OPERATOR,
    SERVICE_TYPE_CHOICES,
    Booking,
    Destination,
    Operator,
    Payment,
    PayoutBatch,
    PayoutLedger,
    Review,
    SplitLine,
    Storefront,
)
from .receipts import receipt_context
from .services.paynow_service import PaynowPaymentService, PaynowServiceError

superuser_required = user_passes_test(lambda u: u.is_superuser, login_url="/operator/login/")

SERVICE_ICONS = {
    "homestay": "bi-house-heart",
    "guide": "bi-signpost-split",
    "artisan": "bi-palette2",
    "experience": "bi-music-note-beamed",
    "other": "bi-stars",
}


# ---------------------------------------------------------------- helpers
def _active_storefronts():
    return Storefront.objects.filter(is_active=True, is_approved=True, operator__is_active=True).select_related(
        "operator", "operator__destination"
    )


def _remember_booking(request, booking):
    mine = request.session.get("my_bookings", [])
    if booking.pk not in mine:
        mine = (mine + [booking.pk])[-30:]
        request.session["my_bookings"] = mine


def _can_view_booking(request, booking):
    user = request.user
    if user.is_authenticated and (user.is_staff or (booking.operator and booking.operator.user_id == user.id)):
        return True
    return booking.pk in request.session.get("my_bookings", [])


def _get_owned_booking(request, pk):
    booking = get_object_or_404(Booking.objects.select_related("storefront__operator__destination"), pk=pk)
    if not _can_view_booking(request, booking):
        raise Http404("Booking not found")
    return booking


def _validate_upload(f, kind):
    if not f:
        return None
    limit_mb = settings.MAX_VIDEO_UPLOAD_MB if kind == "video" else settings.MAX_IMAGE_UPLOAD_MB
    ctype = (getattr(f, "content_type", "") or "").lower()
    if not ctype.startswith(f"{kind}/"):
        return f"{f.name} is not a {kind} file."
    if f.size > limit_mb * 1024 * 1024:
        return f"{f.name} is larger than {limit_mb} MB."
    return None


def _map_points(ranked):
    """Listing pins at their destination, fanned out deterministically so they don't overlap."""
    points = []
    for r in ranked:
        sf, dest = r["storefront"], r["destination"]
        if not dest:
            continue
        h = int(hashlib.md5(str(sf.pk).encode()).hexdigest()[:6], 16)
        dx = ((h % 100) - 50) / 900.0
        dy = (((h // 100) % 100) - 50) / 900.0
        points.append({
            "id": sf.pk,
            "title": sf.title,
            "dest": dest.name,
            "lat": dest.latitude + dy,
            "lng": dest.longitude + dx,
            "price": f"{sf.price:.0f}",
            "level": r["load"].level if r["load"] else "steady",
            "url": reverse("storefront_detail", args=[sf.pk]),
            "img": sf.image_url,
        })
    return points


def _destination_cards(engine, only_with_listings=True):
    cards = []
    for load in engine.report():
        if only_with_listings and load.listing_count == 0:
            continue
        cards.append(load)
    return cards


# ---------------------------------------------------------------- public
def home(request):
    engine = DecentralizationEngine()
    ranked = engine.rank(_active_storefronts())
    loads = engine.report()
    busy = [l for l in loads if l.action == "divert" and l.listing_count]
    room = sorted([l for l in loads if l.level in ("quiet", "steady") and l.listing_count],
                  key=lambda l: (l.pressure, -l.listing_count))
    example = SplitEngine().quote(Decimal("100.00"), "ecocash", None)
    reviews = (
        Review.objects.filter(rating__gte=4, ai_flagged_spam=False)
        .exclude(comment="")
        .select_related("storefront__operator__destination")
        .order_by("-is_verified_guest", "-created_at")[:3]
    )
    return render(request, "core/home.html", {
        "ranked": ranked[:6],
        "busy": busy[:1],
        "room": room[:6],
        "spread_index": engine.spread_index(),
        "total_operators": Operator.objects.filter(is_active=True).count(),
        "total_destinations": sum(1 for l in loads if l.listing_count),
        "total_bookings": Booking.objects.filter(status__in=("confirmed", "completed")).count(),
        "example_split": example,
        "reviews": reviews,
        "destinations": Destination.objects.filter(is_active=True),
        "service_types": SERVICE_TYPE_CHOICES,
    })


def explore_page(request):
    engine = DecentralizationEngine()
    qs = _active_storefronts()

    q = request.GET.get("q", "").strip()[:120]
    dest_slug = request.GET.get("destination", "") or ""
    service_type = request.GET.get("type", "")
    crowd = request.GET.get("crowd", "")
    sort_by = request.GET.get("sort", "recommended")
    view = request.GET.get("view", "grid")
    if view not in ("grid", "gallery", "map"):
        view = "grid"

    # Legacy ?location= links from the old site
    legacy_location = request.GET.get("location", "").strip()
    if legacy_location and not dest_slug:
        match = Destination.match(legacy_location)
        if match:
            dest_slug = match.slug
        elif not q:
            q = legacy_location

    selected_dest = None
    if dest_slug:
        selected_dest = Destination.objects.filter(slug=dest_slug).first()
        if selected_dest:
            qs = qs.filter(operator__destination=selected_dest)
    if service_type in dict(SERVICE_TYPE_CHOICES):
        qs = qs.filter(service_type=service_type)
    max_price = request.GET.get("max_price", "")
    try:
        if max_price:
            qs = qs.filter(price__lte=Decimal(max_price))
    except InvalidOperation:
        max_price = ""

    ranked = engine.rank(qs, query=q, diversify=not selected_dest)
    if crowd == "quiet":
        ranked = [r for r in ranked if r["load"] and r["load"].level == "quiet"]
    if q:
        ranked = [r for r in ranked if r["components"]["relevance"] >= 0.15] or ranked

    if sort_by == "price_low":
        ranked.sort(key=lambda r: r["storefront"].price)
    elif sort_by == "price_high":
        ranked.sort(key=lambda r: -r["storefront"].price)
    elif sort_by == "rating":
        ranked.sort(key=lambda r: -r["components"]["quality"])
    elif sort_by == "newest":
        ranked.sort(key=lambda r: r["storefront"].created_at, reverse=True)

    selected_load = engine.load_for(selected_dest) if selected_dest else None
    alternatives = engine.alternatives_for(selected_dest) if (
        selected_load and selected_load.level in ("busy", "saturated")) else []

    destinations = [l for l in engine.report() if l.listing_count]
    destinations.sort(key=lambda l: l.destination.name)

    return render(request, "core/explore.html", {
        "ranked": ranked,
        "q": q,
        "destinations": destinations,
        "service_types": SERVICE_TYPE_CHOICES,
        "current_destination": dest_slug,
        "selected_dest": selected_dest,
        "selected_load": selected_load,
        "alternatives": alternatives,
        "current_type": service_type,
        "current_sort": sort_by,
        "current_crowd": crowd,
        "max_price": max_price,
        "view": view,
        "map_points": _map_points(ranked),
        "has_filters": any([q, dest_slug, service_type, crowd, max_price]),
    })


def storefront_detail(request, pk):
    storefront = get_object_or_404(
        Storefront.objects.select_related("operator", "operator__destination"), pk=pk
    )
    if not (storefront.is_active and storefront.is_approved) and not (
        request.user.is_staff or (request.user.is_authenticated and storefront.operator.user_id == request.user.id)
    ):
        raise Http404("Listing not available")

    engine = DecentralizationEngine()
    dest = storefront.operator.destination
    load = engine.load_for(dest)
    alternatives = engine.alternatives_for(dest) if load and load.level in ("busy", "saturated") else []

    reviews = storefront.reviews.filter(ai_flagged_spam=False)
    rating_counts = {i: 0 for i in range(5, 0, -1)}
    for r in reviews.values("rating").annotate(n=Count("id")):
        rating_counts[r["rating"]] = r["n"]
    total_reviews = sum(rating_counts.values())
    rating_bars = [
        {"stars": s, "n": n, "pct": int(n / total_reviews * 100) if total_reviews else 0}
        for s, n in rating_counts.items()
    ]

    related_qs = _active_storefronts().exclude(pk=storefront.pk).filter(
        Q(operator__destination=dest) | Q(service_type=storefront.service_type) if dest
        else Q(service_type=storefront.service_type)
    )
    related = engine.rank(related_qs)[:3]
    split = SplitEngine().quote(storefront.price, "ecocash", storefront.operator, storefront.currency)

    return render(request, "core/storefront_detail.html", {
        "storefront": storefront,
        "operator": storefront.operator,
        "destination": dest,
        "load": load,
        "alternatives": alternatives,
        "reviews": reviews[:12],
        "rating_bars": rating_bars,
        "related": related,
        "split": split,
        "today": timezone.localdate(),
        "booking_form": request.session.pop("booking_form", {}),
        "blocks": storefront.blocks.filter(end_date__gte=timezone.localdate())[:8],
        "policy": PlatformSettings.load(),
        "guest_range": range(1, max(storefront.max_guests, 1) + 1),
        "service_icon": SERVICE_ICONS.get(storefront.service_type, "bi-stars"),
    })


def book_storefront(request, pk):
    storefront = get_object_or_404(_active_storefronts(), pk=pk)
    if request.method != "POST":
        return redirect(f"{reverse('storefront_detail', args=[pk])}#book")

    data = request.POST
    errors = {}
    name = data.get("tourist_name", "").strip()[:255]
    email = data.get("tourist_email", "").strip()[:254]
    phone = data.get("guest_phone", "").strip()[:30]
    country = data.get("tourist_country", "").strip()[:100]
    if not name:
        errors["tourist_name"] = _("Enter the name the booking is under.")
    try:
        validate_email(email)
    except ValidationError:
        errors["tourist_email"] = _("Enter an email address so we can send your receipt.")
    try:
        people = int(data.get("num_people", 1))
        if not 1 <= people <= max(storefront.max_guests, 1):
            raise ValueError
    except (TypeError, ValueError):
        errors["num_people"] = _("Choose between 1 and %(n)s guests.") % {"n": storefront.max_guests}
        people = 1
    booking_date = None
    try:
        from datetime import date as _date
        booking_date = _date.fromisoformat(data.get("booking_date", ""))
        if booking_date < timezone.localdate():
            errors["booking_date"] = _("Choose today or a future date.")
        elif booking_date > timezone.localdate() + timedelta(days=540):
            errors["booking_date"] = _("Bookings open up to 18 months ahead.")
    except ValueError:
        errors["booking_date"] = _("Choose the date of your visit.")
    if booking_date and storefront.blocks.filter(start_date__lte=booking_date, end_date__gte=booking_date).exists():
        errors["booking_date"] = _("The host isn't available on that date. Please choose another day.")
    if not data.get("accept_terms"):
        errors["accept_terms"] = _("Please accept the booking terms and cancellation policy.")

    if errors:
        for msg in errors.values():
            messages.error(request, msg)
        request.session["booking_form"] = {k: v for k, v in data.items() if k != "csrfmiddlewaretoken"}
        return redirect(f"{reverse('storefront_detail', args=[pk])}#book")

    booking = Booking.objects.create(
        storefront=storefront,
        operator=storefront.operator,
        tourist_name=name,
        tourist_email=email,
        guest_phone=phone,
        tourist_country=country,
        num_people=people,
        booking_date=booking_date,
        total_amount=storefront.price * people,
        status="pending",
    )
    _remember_booking(request, booking)
    request.session.pop("booking_form", None)
    return redirect("checkout", pk=booking.pk)


def checkout(request, pk):
    booking = _get_owned_booking(request, pk)
    payment = getattr(booking, "payment", None)
    if payment and payment.status == "success":
        return redirect("booking_confirmation", pk=booking.pk)
    if booking.status not in ("pending",):
        messages.error(request, "This booking can no longer be paid. Start a new booking.")
        return redirect("storefront_detail", pk=booking.storefront_id)

    split = SplitEngine().quote(booking.total_amount, "ecocash", booking.operator, booking.storefront.currency)
    ctx = {"booking": booking, "amount": booking.total_amount, "split": split, "storefront": booking.storefront}

    if request.method == "POST":
        method = request.POST.get("method", "")
        phone = "".join(ch for ch in request.POST.get("phone_number", "") if ch.isdigit() or ch == "+")
        if method not in ("card", "ecocash", "onemoney", "innbucks"):
            messages.error(request, "Choose how you'd like to pay.")
            return render(request, "core/checkout.html", ctx)
        if method != "card" and len(phone.lstrip("+")) < 9:
            messages.error(request, "Enter the mobile number that will approve the payment.")
            ctx["selected_method"] = method
            return render(request, "core/checkout.html", ctx)

        service = PaynowPaymentService()
        try:
            if method == "card":
                payment, redirect_url = service.initiate_web_payment(booking)
                return redirect(redirect_url)
            payment, _instructions = service.initiate_mobile_payment(booking, phone, method)
            request.session[f"pay_phone_{booking.pk}"] = phone[-4:]
            return redirect("payment_pending", pk=booking.pk)
        except PaynowServiceError as exc:
            messages.error(request, f"The payment couldn't start: {exc}")
    return render(request, "core/checkout.html", ctx)


def payment_pending(request, pk):
    booking = _get_owned_booking(request, pk)
    payment = getattr(booking, "payment", None)
    if payment is None:
        return redirect("checkout", pk=booking.pk)
    if payment.status == "success":
        return redirect("booking_confirmation", pk=booking.pk)
    return render(request, "core/payment_pending.html", {
        "booking": booking,
        "payment": payment,
        "phone_tail": request.session.get(f"pay_phone_{booking.pk}", ""),
    })


def payment_complete(request):
    """Paynow return URL for card payments — send the guest to their most recent booking."""
    mine = request.session.get("my_bookings", [])
    if mine:
        return redirect("payment_pending", pk=mine[-1])
    return redirect("home")


def booking_confirmation(request, pk):
    booking = _get_owned_booking(request, pk)
    payment = getattr(booking, "payment", None)
    if payment and payment.status == "success" and booking.reference:
        return redirect(f"{reverse('receipt', args=[booking.reference])}?new=1")
    return render(request, "core/booking_confirmation.html", {"booking": booking, "payment": payment})


def receipt(request, reference):
    booking = get_object_or_404(
        Booking.objects.select_related("storefront__operator__destination"), reference=reference.upper()
    )
    payment = getattr(booking, "payment", None)
    if payment is None or payment.status not in ("success", "refunded"):
        if _can_view_booking(request, booking):
            return render(request, "core/booking_confirmation.html", {"booking": booking, "payment": payment})
        raise Http404("Receipt not found")
    ctx = receipt_context(payment, request)
    ctx["just_paid"] = request.GET.get("new") == "1"
    return render(request, "core/receipt.html", ctx)


def receipt_verify(request, receipt_number):
    payment = Payment.objects.filter(receipt_number=receipt_number.upper()).select_related(
        "booking__storefront__operator"
    ).first()
    return render(request, "core/receipt_verify.html", {"payment": payment, "receipt_number": receipt_number})


def about_page(request):
    engine = DecentralizationEngine()
    return render(request, "core/about.html", {
        "total_operators": Operator.objects.filter(is_active=True).count(),
        "total_storefronts": _active_storefronts().count(),
        "total_bookings": Booking.objects.filter(status__in=("confirmed", "completed")).count(),
        "example_split": SplitEngine().quote(Decimal("100.00"), "ecocash", None),
        "policy_rates": SplitEngine().policy,
        "spread_index": engine.spread_index(),
    })


def submit_review(request, pk):
    storefront = get_object_or_404(Storefront, pk=pk)
    if request.method != "POST":
        return redirect("storefront_detail", pk=pk)
    reviewer_name = request.POST.get("reviewer_name", "").strip()[:80] or "Guest"
    try:
        rating = min(5, max(1, int(request.POST.get("rating", 5))))
    except ValueError:
        rating = 5
    comment = request.POST.get("comment", "").strip()[:2000]
    booking_ref = request.POST.get("booking_reference", "").strip().upper()

    mod_result = AIModerationEngine.analyze_guest_review(comment)
    is_spam = mod_result.get("is_spam", False) or not mod_result.get("is_safe", True)
    is_verified = bool(booking_ref) and Booking.objects.filter(
        storefront=storefront, reference=booking_ref, status__in=("confirmed", "completed")
    ).exists()

    Review.objects.create(
        storefront=storefront,
        operator=storefront.operator,
        reviewer_name=reviewer_name,
        guest_name=reviewer_name,
        rating=rating,
        comment=comment,
        content=comment,
        ai_flagged_spam=is_spam,
        is_verified_guest=is_verified,
    )
    if is_spam:
        messages.warning(request, "Thanks — your review is held for a quick check before it appears.")
    elif is_verified:
        messages.success(request, "Review published with a verified-stay badge.")
    else:
        messages.success(request, "Review published.")
    return redirect(f"{reverse('storefront_detail', args=[pk])}#reviews")


# ------------------------------------------------------------ onboarding
def onboard_operator(request):
    if request.user.is_authenticated and getattr(request.user, "operator_profile", None):
        return redirect("operator_dashboard_view")

    destinations = Destination.objects.filter(is_active=True)
    ctx = {"destinations": destinations, "languages": LANGUAGE_CHOICES,
           "payout_methods": PAYOUT_METHOD_CHOICES_OPERATOR, "form": request.POST}
    if request.method != "POST":
        return render(request, "core/onboard_operator.html", ctx)

    p = request.POST
    errors = []
    if not PlatformSettings.load().allow_new_hosts:
        messages.error(request, _("New host sign-ups are paused at the moment. Please try again soon."))
        return render(request, "core/onboard_operator.html", ctx)
    if not p.get("accept_terms"):
        errors.append(_("Please accept the host agreement and privacy policy."))
    username = p.get("username", "").strip()
    password = p.get("password", "")
    full_name = p.get("full_name", "").strip()
    phone = p.get("phone_number", "").strip()
    dest = destinations.filter(slug=p.get("destination", "")).first()
    location = (dest.name if dest else p.get("location", "").strip())

    if not full_name:
        errors.append("Enter your name or business name.")
    if len("".join(c for c in phone if c.isdigit())) < 9:
        errors.append("Enter a phone number guests and the platform can reach.")
    if not location:
        errors.append("Choose where you host guests.")
    if not username or User.objects.filter(username__iexact=username).exists():
        errors.append("That username is taken — try another.")
    try:
        password_validation.validate_password(password)
    except ValidationError as exc:
        errors.extend(exc.messages)
    pic = request.FILES.get("profile_picture")
    if pic and (err := _validate_upload(pic, "image")):
        errors.append(err)

    if errors:
        for e in errors:
            messages.error(request, e)
        return render(request, "core/onboard_operator.html", ctx)

    user = User.objects.create_user(username=username, password=password)
    operator = Operator.objects.create(
        user=user,
        full_name=full_name,
        phone_number=phone,
        location=location,
        destination=dest,
        province=dest.province if dest else "",
        preferred_language=p.get("preferred_language", "sn"),
        payout_number=p.get("payout_number", "").strip() or phone,
        payout_method=p.get("payout_method", "ecocash"),
        email=p.get("email", "").strip()[:254],
        devolution_boost=dest.devolution_boost if dest else 1.0,
    )
    if pic:
        operator.profile_picture = pic
        operator.save(update_fields=["profile_picture"])
    login(request, user)
    messages.success(request, "Your host account is ready. Now tell us about what you offer.")
    return redirect("generate_storefront", operator_id=operator.id)


@login_required(login_url="operator_login")
def generate_storefront(request, operator_id):
    if request.user.is_staff:
        operator = get_object_or_404(Operator, pk=operator_id)
    else:
        operator = get_object_or_404(Operator, pk=operator_id, user=request.user)

    step = "describe"
    draft = request.session.get(f"draft_{operator.pk}")

    if request.method == "POST" and "generate" in request.POST:
        raw = request.POST.get("raw_input_text", "").strip()
        if len(raw) < 15:
            messages.error(request, "Tell us a little more — what you offer, where, and the price.")
        else:
            structured = generate_storefront_from_text(raw)
            token = request.POST.get("voice_token", "")
            if token not in request.session.get("voice_tokens", []):
                token = ""
            draft = {
                "voice_token": token,
                "raw_input_text": raw,
                "title": structured.get("title", "")[:150],
                "description": structured.get("description", raw),
                "service_type": structured.get("service_type", "other"),
                "highlights": structured.get("highlights", ""),
                "price": str(structured.get("price", "15.00")),
            }
            request.session[f"draft_{operator.pk}"] = draft
            step = "review"

    elif request.method == "POST" and "publish" in request.POST:
        p = request.POST
        errors = []
        title = p.get("title", "").strip()[:150]
        description = p.get("description", "").strip()
        try:
            price = Decimal(p.get("price", "0")).quantize(Decimal("0.01"))
            if price <= 0:
                raise InvalidOperation
        except InvalidOperation:
            errors.append("Enter a price greater than zero.")
            price = Decimal("0")
        if not title:
            errors.append("Give your listing a title.")
        if not description:
            errors.append("Add a description guests can read.")
        image = request.FILES.get("image_file")
        video = request.FILES.get("video_file")
        panorama = request.FILES.get("panorama_file")
        gallery = request.FILES.getlist("gallery_files")
        if not image:
            errors.append("Add a main photo — listings with a photo get far more bookings.")
        for f, kind in [(image, "image"), (video, "video"), (panorama, "image")] + [(g, "image") for g in gallery]:
            if f and (err := _validate_upload(f, kind)):
                errors.append(err)
        draft = {k: p.get(k, "") for k in ("raw_input_text", "title", "description", "service_type", "highlights", "price", "duration", "voice_token")}
        if draft["voice_token"] not in request.session.get("voice_tokens", []):
            draft["voice_token"] = ""
        draft["max_guests"] = p.get("max_guests", "8")
        if errors:
            for e in errors:
                messages.error(request, e)
            step = "review"
        else:
            raw = draft["raw_input_text"] or description
            service_type = draft["service_type"] if draft["service_type"] in dict(SERVICE_TYPE_CHOICES) else "other"
            try:
                max_guests = min(50, max(1, int(draft["max_guests"])))
            except ValueError:
                max_guests = 8
            storefront = Storefront.objects.create(
                operator=operator,
                raw_input_text=raw,
                title=title,
                description=description,
                service_type=service_type,
                highlights=draft["highlights"][:500],
                duration=draft.get("duration", "")[:60],
                max_guests=max_guests,
                price=price,
                image_file=image,
                video_file=video,
                panorama_file=panorama,
                embedding=vectorize_text(description),
                is_approved=not PlatformSettings.load().require_listing_approval,
            )
            if draft["voice_token"]:
                storefront.voice_note.name = draft["voice_token"]
                storefront.save(update_fields=["voice_note"])
            if gallery:
                paths = [default_storage.save(f"storefronts/gallery/{g.name}", g) for g in gallery[:12]]
                storefront.gallery_files = ", ".join(paths)
                storefront.save(update_fields=["gallery_files"])
            request.session.pop(f"draft_{operator.pk}", None)
            if storefront.is_approved:
                messages.success(request, _("Published. Your listing is live and bookable."))
            else:
                messages.success(request, _("Sent for review. We'll publish it once the platform team has checked it."))
            return redirect("storefront_detail", pk=storefront.pk)

    elif request.GET.get("step") == "review" and draft:
        step = "review"
    elif request.GET.get("restart"):
        request.session.pop(f"draft_{operator.pk}", None)
        draft = None

    return render(request, "core/generate_storefront.html", {
        "operator": operator,
        "step": step,
        "draft": draft or {},
        "service_types": SERVICE_TYPE_CHOICES,
    })


def operator_logout(request):
    logout(request)
    return redirect("home")


@login_required(login_url="operator_login")
def operator_dashboard(request, operator_id):
    """Legacy /my-storefronts/<id>/ URL — the portal now always shows your own data."""
    return redirect("operator_dashboard_view")


@login_required(login_url="operator_login")
def edit_storefront(request, pk):
    return redirect("operator_edit_storefront", pk=pk)


@login_required(login_url="operator_login")
def delete_storefront(request, pk):
    return redirect("operator_delete_storefront", pk=pk)


# ------------------------------------------------------------------ admin
@superuser_required
def admin_dashboard(request):
    engine = DecentralizationEngine()
    report = engine.report()
    since = timezone.now() - timedelta(days=30)

    paid = Payment.objects.filter(status="success")
    split_totals = {
        row["party"]: row["total"]
        for row in SplitLine.objects.filter(payment__status="success").values("party").annotate(total=Sum("amount"))
    }
    gmv = paid.aggregate(t=Sum("gross_amount"))["t"] or Decimal("0")
    gmv_30 = paid.filter(created_at__gte=since).aggregate(t=Sum("gross_amount"))["t"] or Decimal("0")

    # Daily bookings, last 30 days
    daily = {
        row["d"]: row["n"]
        for row in Booking.objects.filter(created_at__gte=since).annotate(d=TruncDate("created_at"))
        .values("d").annotate(n=Count("id"))
    }
    today = timezone.localdate()
    days = [today - timedelta(days=i) for i in range(29, -1, -1)]
    chart_daily = {"labels": [d.strftime("%d %b") for d in days], "values": [daily.get(d, 0) for d in days]}

    rev_by_dest = defaultdict(Decimal)
    for row in paid.values("booking__storefront__operator__destination__name").annotate(t=Sum("gross_amount")):
        rev_by_dest[row["booking__storefront__operator__destination__name"] or "Unassigned"] += row["t"] or 0
    chart_dest = sorted(rev_by_dest.items(), key=lambda kv: -kv[1])

    payouts = PayoutService()
    pending_rows = list(payouts.pending_by_operator())
    pending_total = sum((r["total"] for r in pending_rows), Decimal("0"))
    min_payout = payouts.min_payout

    top_operators = (
        Operator.objects.annotate(
            earned=Sum("payouts__amount", filter=Q(payouts__status__in=("pending", "batched", "paid"))),
            n_bookings=Count("bookings", filter=Q(bookings__status__in=("confirmed", "completed")), distinct=True),
        ).select_related("destination").order_by("-earned")[:8]
    )

    return render(request, "core/admin_dashboard.html", {
        "portal_admin": True,
        "nav": "overview",
        "report": report,
        "spread_index": engine.spread_index(),
        "hub_share": engine.hub_share(),
        "gmv": gmv,
        "gmv_30": gmv_30,
        "host_total": split_totals.get("operator", Decimal("0")),
        "community_total": split_totals.get("community", Decimal("0")),
        "platform_total": split_totals.get("platform", Decimal("0")),
        "processor_total": split_totals.get("processor", Decimal("0")),
        "total_operators": Operator.objects.count(),
        "total_storefronts": Storefront.objects.filter(is_active=True).count(),
        "bookings_30": Booking.objects.filter(created_at__gte=since).count(),
        "confirmed_30": Booking.objects.filter(created_at__gte=since, status__in=("confirmed", "completed")).count(),
        "flagged_reviews": Review.objects.filter(ai_flagged_spam=True).count(),
        "chart_daily": chart_daily,
        "chart_dest": {"labels": [k for k, _ in chart_dest], "values": [float(v) for _, v in chart_dest]},
        "map_destinations": [
            {"name": l.destination.name, "lat": l.destination.latitude, "lng": l.destination.longitude,
             "level": l.level, "pct": l.pressure_pct, "listings": l.listing_count, "tier": l.destination.get_tier_display()}
            for l in report
        ],
        "pending_rows": pending_rows,
        "pending_total": pending_total,
        "min_payout": min_payout,
        "batches": PayoutBatch.objects.all()[:6],
        "recent_bookings": Booking.objects.select_related("storefront__operator__destination", "payment")
        .order_by("-created_at")[:8],
        "top_operators": top_operators,
    })


@superuser_required
@require_POST
def admin_rebalance(request):
    n = DecentralizationEngine().apply_recommended_boosts()
    messages.success(request, f"Ranking boosts updated for {n} destination{'s' if n != 1 else ''}.")
    return redirect(f"{reverse('admin_dashboard')}#routing")


@superuser_required
@require_POST
def admin_create_batch(request):
    batch = PayoutService().build_batch(user=request.user)
    if batch is None:
        messages.warning(request, "No hosts have reached the minimum payout yet.")
        return redirect(f"{reverse('admin_dashboard')}#payouts")
    messages.success(request, f"Payout batch {batch.reference} created for {batch.entry_count} bookings.")
    return redirect("admin_payout_batch", reference=batch.reference)


@superuser_required
def admin_payout_batch(request, reference):
    batch = get_object_or_404(PayoutBatch, reference=reference)
    service = PayoutService()
    if request.method == "POST":
        op_id = request.POST.get("operator_id") or None
        service.mark_paid(batch, operator_id=op_id, transfer_reference=request.POST.get("transfer_reference", "")[:100])
        messages.success(request, "Marked as paid.")
        return redirect("admin_payout_batch", reference=reference)
    transfers = list(service.transfers(batch))
    if request.GET.get("format") == "csv":
        resp = HttpResponse(content_type="text/csv")
        resp["Content-Disposition"] = f'attachment; filename="{batch.reference}.csv"'
        w = csv.writer(resp)
        w.writerow(["operator", "channel", "number", "bookings", "amount_usd", "status"])
        for t in transfers:
            w.writerow([t["operator__full_name"], t["payout_channel"], t["payout_phone"], t["entries"], t["total"], t["status"]])
        return resp
    return render(request, "core/admin_payout_batch.html", {
        "batch": batch, "transfers": transfers, "portal_admin": True, "nav": "payouts",
    })


@superuser_required
def delete_operator(request, pk):
    operator = get_object_or_404(Operator, pk=pk)
    if request.method == "POST":
        operator.is_active = False
        operator.save(update_fields=["is_active"])
        operator.storefronts.update(is_active=False)
        messages.success(request, f"{operator.full_name} was deactivated and their listings hidden.")
    return redirect("admin_dashboard")


# ------------------------------------------------------- manage & cancel
def manage_booking(request):
    """Find a booking with its reference and the email used to make it."""
    if request.method == "POST":
        ref = request.POST.get("reference", "").strip().upper().replace(" ", "")
        if ref and not ref.startswith("SDZ-"):
            ref = "SDZ-" + ref.replace("SDZ", "").lstrip("-")
        email = request.POST.get("email", "").strip()
        booking = Booking.objects.filter(reference=ref).filter(
            Q(guest_email__iexact=email) | Q(tourist_email__iexact=email)).first() if (ref and email) else None
        if booking:
            _remember_booking(request, booking)
            return redirect("booking_manage", pk=booking.pk)
        messages.error(request, _("We couldn't find a booking with that reference and email. Check both and try again."))
    return render(request, "core/manage_booking.html", {"form": request.POST})


def booking_manage(request, pk):
    booking = _get_owned_booking(request, pk)
    payment = getattr(booking, "payment", None)
    return render(request, "core/booking_manage.html", {
        "booking": booking,
        "payment": payment,
        "quote": refund_engine.quote(booking, "guest"),
        "refunds": booking.refunds.all(),
        "policy": PlatformSettings.load(),
    })


@require_POST
def cancel_booking_guest(request, pk):
    booking = _get_owned_booking(request, pk)
    try:
        refund = refund_engine.cancel_booking(booking, by="guest", reason=request.POST.get("reason", "")[:300])
    except ValueError as exc:
        messages.error(request, str(exc))
        return redirect("booking_manage", pk=pk)
    if refund and refund.amount > 0:
        messages.success(request, _("Booking cancelled. Your refund of %(amount)s is on its way.") % {"amount": f"${refund.amount}"})
    else:
        messages.success(request, _("Booking cancelled."))
    return redirect("booking_manage", pk=pk)


def booking_ics(request, reference):
    booking = get_object_or_404(Booking.objects.select_related("storefront__operator__destination"),
                                reference=reference.upper())
    if booking.status not in ("confirmed", "completed") or not booking.booking_date:
        raise Http404
    sf = booking.storefront
    dest = sf.operator.destination
    start = booking.booking_date.strftime("%Y%m%d")
    end = (booking.booking_date + timedelta(days=1)).strftime("%Y%m%d")
    esc = lambda t: (t or "").replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;").replace("\n", "\\n")
    body = "\r\n".join([
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Smart Dzimbabwe//Bookings//EN", "BEGIN:VEVENT",
        f"UID:{booking.reference}@smartdzimbabwe", f"DTSTAMP:{timezone.now():%Y%m%dT%H%M%SZ}",
        f"DTSTART;VALUE=DATE:{start}", f"DTEND;VALUE=DATE:{end}",
        f"SUMMARY:{esc(sf.title)}",
        f"LOCATION:{esc(dest.name + ', ' + dest.province if dest else sf.operator.location)}",
        f"DESCRIPTION:{esc(f'Booking {booking.reference} with {sf.operator.full_name} ({sf.operator.phone_number}). {booking.num_people} guest(s).')}",
        "END:VEVENT", "END:VCALENDAR", "",
    ])
    resp = HttpResponse(body, content_type="text/calendar; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="{booking.reference}.ics"'
    return resp


LEGAL_PAGES = {
    "privacy": "core/legal/privacy.html",
    "terms": "core/legal/terms.html",
    "cancellations": "core/legal/cancellations.html",
    "host-agreement": "core/legal/host_agreement.html",
}


def legal_page(request, slug):
    template = LEGAL_PAGES.get(slug)
    if not template:
        raise Http404
    return render(request, template, {"policy": PlatformSettings.load(), "slug": slug, "updated": "6 December 2026"})


def custom_404(request, exception):
    return render(request, "core/404.html", status=404)
