"""
API for the Smart Dzimbabwe phone apps (traveler app and partner app).

Mounted at /api/mobile/v1/. It reuses the website's own engines (ranking,
splits, Paynow, refunds, payouts), so a booking made in the app behaves exactly
like one made on the site. JSON keys are camelCase to match the apps' models.

Sign-in uses DRF tokens (Authorization: Token <key>). Guests never sign in:
a booking is reached with its reference *and* the email it was made with, the
same rule as the website's "My booking" page.
"""
import logging
from datetime import date as date_cls, timedelta
from decimal import Decimal, InvalidOperation

from django.contrib.auth import authenticate, password_validation
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.files.storage import default_storage
from django.core.validators import validate_email
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.authentication import TokenAuthentication
from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny, BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from .ai_engine import generate_storefront_from_text, vectorize_text
from .engines import refunds as refund_engine
from .engines.decentralization import DecentralizationEngine
from .engines.splits import SplitEngine
from .models import (
    LANGUAGE_CHOICES,
    PAYOUT_METHOD_CHOICES_OPERATOR,
    SERVICE_TYPE_CHOICES,
    Booking,
    Destination,
    Operator,
    Payment,
    PayoutLedger,
    PlatformSettings,
    Storefront,
)
from .services.paynow_service import PaynowPaymentService, PaynowServiceError

logger = logging.getLogger(__name__)

SERVICE_LABELS = {
    "homestay": "Homestay",
    "guide": "Local Guide",
    "artisan": "Craft",
    "experience": "Cultural Experience",
    "other": "Experience",
}
MOBILE_METHODS = ("ecocash", "onemoney", "innbucks")


# ----------------------------------------------------------------- helpers
def _abs(request, url: str) -> str | None:
    if not url:
        return None
    return url if url.startswith(("http://", "https://")) else request.build_absolute_uri(url)


def _money(value) -> float:
    return float(value or 0)


def _duration_hours(label: str) -> int:
    """Rough hours for a duration label ("Half day", "1 night", "3 hours")."""
    text = (label or "").lower()
    digits = "".join(ch for ch in text if ch.isdigit())
    n = int(digits) if digits else 1
    if "night" in text:
        return 24 * n
    if "full day" in text or "day" in text and "half" not in text:
        return 8 * n
    if "half" in text:
        return 4
    if "hour" in text or "hr" in text:
        return n
    return 2


def _clean_phone(raw: str) -> str:
    return "".join(ch for ch in (raw or "") if ch.isdigit() or ch == "+")


def _errors(*messages, code=status.HTTP_400_BAD_REQUEST, field_errors=None):
    body = {"error": messages[0] if messages else "Something is wrong with the request."}
    if len(messages) > 1:
        body["errors"] = list(messages)
    if field_errors:
        body["fields"] = field_errors
    return Response(body, status=code)


def experience_json(request, sf: Storefront, load=None, detail: bool = False) -> dict:
    op = sf.operator
    dest = op.destination
    n = getattr(sf, "_rating_n", None)
    avg = getattr(sf, "_rating_sum_avg", None)
    if n is None:
        n, avg = sf.review_count, sf.average_rating
    photos = [_abs(request, p) for p in sf.all_photos]
    out = {
        "id": str(sf.pk),
        "title": sf.title,
        "operatorName": op.full_name,
        "location": dest.name if dest else op.location,
        "region": (dest.province if dest else op.province) or op.location,
        "category": SERVICE_LABELS.get(sf.service_type, "Experience"),
        "serviceType": sf.service_type,
        "pricePerPerson": _money(sf.price),
        "currency": sf.currency,
        "rating": round(float(avg or 0), 1),
        "reviewCount": int(n or 0),
        "description": sf.description,
        "highlights": sf.highlights_list,
        "duration": sf.duration,
        "durationHours": _duration_hours(sf.duration),
        "maxGuests": sf.max_guests,
        "imageUrl": photos[0] if photos else None,
        "photos": photos,
        "crowd": load.level if load else None,
        "hostVerified": op.is_verified,
    }
    if detail:
        today = timezone.localdate()
        policy = PlatformSettings.load()
        split = SplitEngine().quote(sf.price, "ecocash", op, sf.currency)
        out.update({
            "videoUrl": _abs(request, sf.video_url),
            "hostSince": op.created_at.date().isoformat() if op.created_at else None,
            "blockedDates": [
                {"start": b.start_date.isoformat(), "end": b.end_date.isoformat()}
                for b in sf.blocks.filter(end_date__gte=today)[:30]
            ],
            "hostSharePercent": split.host_share_pct,
            "fullRefundHours": policy.full_refund_hours,
            "partialRefundHours": policy.partial_refund_hours,
            "partialRefundPercent": policy.partial_refund_percent,
            "reviews": [
                {
                    "name": r.reviewer_name or r.guest_name or "Guest",
                    "rating": r.rating,
                    "text": r.content or r.comment,
                    "verified": r.is_verified_guest,
                    "date": r.created_at.date().isoformat(),
                }
                for r in sf.reviews.filter(ai_flagged_spam=False).order_by("-created_at")[:10]
            ],
        })
    return out


def booking_json(request, booking: Booking, engine: DecentralizationEngine | None = None) -> dict:
    payment = getattr(booking, "payment", None)
    sf = booking.storefront
    load = (engine or DecentralizationEngine()).load_for(sf.operator.destination) if sf else None
    q = refund_engine.quote(booking, "guest")
    split = None
    if payment and payment.status in ("success", "partially_refunded", "refunded"):
        split = [
            {"label": line.label, "party": line.party, "amount": _money(line.amount)}
            for line in payment.split_lines.filter(is_reversal=False)
        ]
    return {
        "id": str(booking.pk),
        "reference": booking.reference,
        "status": booking.status,
        "date": booking.booking_date.isoformat() if booking.booking_date else None,
        "guests": booking.num_people,
        "guestName": booking.tourist_name or booking.guest_name,
        "email": booking.tourist_email or booking.guest_email,
        "totalPaid": _money(booking.total_amount),
        "amount": _money(booking.total_amount),
        "currency": sf.currency if sf else "USD",
        "experience": experience_json(request, sf, load) if sf else None,
        "payment": None if payment is None else {
            "status": payment.status,
            "method": payment.method,
            "reference": payment.reference,
            "receiptNumber": payment.receipt_number,
            "paidAt": payment.paid_at.isoformat() if payment.paid_at else None,
        },
        "split": split,
        "receiptUrl": _abs(request, f"/receipt/{booking.reference}/") if payment and payment.status == "success" else None,
        "canCancel": q.can_cancel,
        "refundPercent": q.percent,
        "refundAmount": _money(q.amount),
        "refundNote": str(q.reason),
        "refunds": [
            {"amount": _money(r.amount), "status": r.status, "channel": r.channel}
            for r in booking.refunds.all()
        ],
    }


def _guest_booking(request, reference: str) -> Booking | None:
    """A booking is only shown to someone who knows its reference *and* email."""
    email = (request.data.get("email") if request.method != "GET" else request.GET.get("email")) or ""
    ref = (reference or "").strip().upper().replace(" ", "")
    if ref and not ref.startswith("SDZ-"):
        ref = "SDZ-" + ref.replace("SDZ", "").lstrip("-")
    if not (ref and email.strip()):
        return None
    return (
        Booking.objects.select_related("storefront__operator__destination", "payment")
        .filter(reference=ref)
        .filter(Q(guest_email__iexact=email.strip()) | Q(tourist_email__iexact=email.strip()))
        .first()
    )


def _poll(payment: Payment):
    """Ask Paynow whether a pending payment went through (same as the website's poll)."""
    if payment.status != "pending" or not payment.poll_url:
        return
    service = PaynowPaymentService()
    try:
        result = service.check_payment_status(payment.poll_url, payment=payment)
        if getattr(result, "paid", False):
            service.confirm_payment_and_create_payout(payment, {"source": "app-poll"})
        elif str(getattr(result, "status", "")).lower() in ("cancelled", "failed"):
            service.mark_payment_failed(payment, {"source": "app-poll"})
        payment.refresh_from_db()
    except Exception:
        logger.exception("App poll failed for %s", payment.reference)


# ------------------------------------------------------------- permissions
class IsHost(BasePermission):
    message = "This account isn't linked to a host profile."

    def has_permission(self, request, view):
        return bool(
            request.user and request.user.is_authenticated
            and Operator.objects.filter(user=request.user, is_active=True).exists()
        )


class IsStaff(BasePermission):
    message = "This needs a platform staff account."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_staff)


class LoginThrottle(AnonRateThrottle):
    scope = "mobile_login"
    rate = "10/min"


class _Public(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]


class _Host(APIView):
    authentication_classes = [TokenAuthentication]
    permission_classes = [IsAuthenticated, IsHost]

    def operator(self, request) -> Operator:
        return Operator.objects.select_related("destination").get(user=request.user)


class _Staff(APIView):
    authentication_classes = [TokenAuthentication]
    permission_classes = [IsAuthenticated, IsStaff]


# ----------------------------------------------------------------- public
class ExperienceList(_Public):
    def get(self, request):
        qs = Storefront.objects.filter(is_active=True, is_approved=True, operator__is_active=True)
        q = request.GET.get("q", "").strip()[:120]
        service_type = request.GET.get("type", "")
        if service_type in dict(SERVICE_TYPE_CHOICES):
            qs = qs.filter(service_type=service_type)
        dest = request.GET.get("destination", "")
        if dest:
            qs = qs.filter(operator__destination__slug=dest)
        engine = DecentralizationEngine()
        ranked = engine.rank(qs, query=q, diversify=not dest)
        if q:
            ranked = [r for r in ranked if r["components"]["relevance"] >= 0.15] or ranked
        if request.GET.get("crowd") == "quiet":
            ranked = [r for r in ranked if r["load"] and r["load"].level == "quiet"]
        return Response({
            "results": [experience_json(request, r["storefront"], r["load"]) for r in ranked[:100]],
        })


class ExperienceDetail(_Public):
    def get(self, request, pk):
        sf = get_object_or_404(
            Storefront.objects.select_related("operator__destination"),
            pk=pk, is_active=True, is_approved=True, operator__is_active=True,
        )
        load = DecentralizationEngine().load_for(sf.operator.destination)
        return Response(experience_json(request, sf, load, detail=True))


class Categories(_Public):
    def get(self, request):
        return Response({
            "categories": [{"value": k, "label": SERVICE_LABELS[k]} for k, _ in SERVICE_TYPE_CHOICES if k != "other"],
            "destinations": [
                {"slug": d.slug, "name": d.name, "province": d.province}
                for d in Destination.objects.filter(is_active=True).order_by("name")
            ],
        })


class CreateBooking(_Public):
    def post(self, request):
        d = request.data
        sf = Storefront.objects.filter(
            pk=d.get("experienceId") or 0, is_active=True, is_approved=True, operator__is_active=True
        ).select_related("operator").first()
        if sf is None:
            return _errors("This experience isn't available to book.", code=status.HTTP_404_NOT_FOUND)
        fields = {}
        name = str(d.get("name", "")).strip()[:255]
        email = str(d.get("email", "")).strip()[:254]
        phone = _clean_phone(str(d.get("phone", "")))[:30]
        country = str(d.get("country", "")).strip()[:100]
        if not name:
            fields["name"] = "Enter the name the booking is under."
        try:
            validate_email(email)
        except ValidationError:
            fields["email"] = "Enter an email address so we can send your receipt."
        try:
            guests = int(d.get("guests", 1))
            if not 1 <= guests <= max(sf.max_guests, 1):
                raise ValueError
        except (TypeError, ValueError):
            fields["guests"] = f"Choose between 1 and {sf.max_guests} guests."
            guests = 1
        visit = None
        try:
            visit = date_cls.fromisoformat(str(d.get("date", ""))[:10])
            if visit < timezone.localdate():
                fields["date"] = "Choose today or a future date."
            elif visit > timezone.localdate() + timedelta(days=540):
                fields["date"] = "Bookings open up to 18 months ahead."
            elif sf.blocks.filter(start_date__lte=visit, end_date__gte=visit).exists():
                fields["date"] = "The host isn't available on that date. Please choose another day."
        except ValueError:
            fields["date"] = "Choose the date of your visit."
        if not d.get("acceptTerms"):
            fields["acceptTerms"] = "Please accept the booking terms and cancellation policy."
        if fields:
            return _errors(*fields.values(), field_errors=fields)

        booking = Booking.objects.create(
            storefront=sf, operator=sf.operator, tourist_name=name, tourist_email=email,
            guest_phone=phone, tourist_country=country, num_people=guests, booking_date=visit,
            total_amount=sf.price * guests, status="pending",
        )
        return Response(booking_json(request, booking), status=status.HTTP_201_CREATED)


class GuestBooking(_Public):
    """Look up a booking (and, while its payment is pending, ask Paynow how it went)."""

    def get(self, request, reference):
        booking = _guest_booking(request, reference)
        if booking is None:
            return _errors("We couldn't find a booking with that reference and email.", code=status.HTTP_404_NOT_FOUND)
        payment = getattr(booking, "payment", None)
        if payment and payment.status == "pending":
            _poll(payment)
            booking.refresh_from_db()
        return Response(booking_json(request, booking))


class PayBooking(_Public):
    """Start paying: a mobile-money prompt on the payer's phone, or a card page to open."""

    def post(self, request, reference):
        booking = _guest_booking(request, reference)
        if booking is None:
            return _errors("We couldn't find a booking with that reference and email.", code=status.HTTP_404_NOT_FOUND)
        payment = getattr(booking, "payment", None)
        if payment and payment.status == "success":
            return Response(booking_json(request, booking))
        if booking.status != "pending":
            return _errors("This booking can no longer be paid. Start a new booking.", code=status.HTTP_409_CONFLICT)
        method = str(request.data.get("method", "")).lower()
        phone = _clean_phone(str(request.data.get("phone", "")))
        if method not in MOBILE_METHODS + ("card",):
            return _errors("Choose how you'd like to pay.")
        if method != "card" and len(phone.lstrip("+")) < 9:
            return _errors("Enter the mobile number that will approve the payment.", field_errors={"phone": "Enter a mobile number."})
        service = PaynowPaymentService()
        try:
            if method == "card":
                _payment, url = service.initiate_web_payment(booking)
                booking.refresh_from_db()
                body = booking_json(request, booking)
                # Paynow's card page. In mock mode (no Paynow keys) there is no
                # page to open: the app just waits and the payment approves itself.
                body["redirectUrl"] = url if str(url).startswith(("http://", "https://")) else None
                return Response(body)
            _payment, instructions = service.initiate_mobile_payment(booking, phone, method)
        except PaynowServiceError as exc:
            return _errors(f"The payment couldn't start: {exc}", code=status.HTTP_502_BAD_GATEWAY)
        booking.refresh_from_db()
        body = booking_json(request, booking)
        body["instructions"] = instructions if isinstance(instructions, str) else ""
        return Response(body)


class CancelBooking(_Public):
    def post(self, request, reference):
        booking = _guest_booking(request, reference)
        if booking is None:
            return _errors("We couldn't find a booking with that reference and email.", code=status.HTTP_404_NOT_FOUND)
        try:
            refund_engine.cancel_booking(booking, by="guest", reason=str(request.data.get("reason", ""))[:300])
        except ValueError as exc:
            return _errors(str(exc), code=status.HTTP_409_CONFLICT)
        booking.refresh_from_db()
        return Response(booking_json(request, booking))


class ReviewBooking(_Public):
    """A guest reviews a booking they paid for; it carries the verified-stay badge
    and goes through the same moderation as reviews on the website."""

    def post(self, request, reference):
        from .ai_engine import AIModerationEngine
        from .models import Review
        booking = _guest_booking(request, reference)
        if booking is None:
            return _errors("We couldn't find a booking with that reference and email.", code=status.HTTP_404_NOT_FOUND)
        if booking.status not in ("confirmed", "completed") or booking.storefront is None:
            return _errors("You can review a booking once it's paid.", code=status.HTTP_409_CONFLICT)
        text = str(request.data.get("text", "")).strip()[:2000]
        try:
            rating = min(5, max(1, int(request.data.get("rating", 5))))
        except (TypeError, ValueError):
            rating = 5
        name = (str(request.data.get("name", "")).strip() or booking.tourist_name or "Guest")[:80]
        mod = AIModerationEngine.analyze_guest_review(text)
        held = mod.get("is_spam", False) or not mod.get("is_safe", True)
        Review.objects.create(
            storefront=booking.storefront, operator=booking.operator, reviewer_name=name, guest_name=name,
            rating=rating, comment=text, content=text, ai_flagged_spam=held, is_verified_guest=True,
        )
        return Response({"published": not held,
                         "message": "Thanks. Your review is held for a quick check before it appears." if held
                         else "Review published with a verified-stay badge."}, status=status.HTTP_201_CREATED)


# -------------------------------------------------------------------- auth
def _account_json(user: User, token: Token) -> dict:
    op = Operator.objects.filter(user=user).first()
    return {
        "token": token.key,
        "role": "operator" if op else "admin",
        "name": op.full_name if op else (user.get_full_name() or user.username),
        "username": user.username,
        "operatorId": str(op.pk) if op else None,
    }


class Login(_Public):
    throttle_classes = [LoginThrottle]

    def post(self, request):
        ident = str(request.data.get("username") or request.data.get("email") or "").strip()
        password = str(request.data.get("password", ""))
        role = str(request.data.get("role", "")).lower()
        user = authenticate(request, username=ident, password=password) if ident and password else None
        if user is None and "@" in ident:
            match = (
                User.objects.filter(email__iexact=ident).first()
                or User.objects.filter(operator_profile__email__iexact=ident).first()
            )
            if match:
                user = authenticate(request, username=match.username, password=password)
        if user is None:
            return _errors("That username and password don't match. Check both and try again.",
                           code=status.HTTP_401_UNAUTHORIZED)
        is_host = Operator.objects.filter(user=user, is_active=True).exists()
        if role == "admin" and not user.is_staff:
            return _errors("This account doesn't have platform staff access.", code=status.HTTP_403_FORBIDDEN)
        if role == "operator" and not is_host:
            return _errors("This account isn't linked to a host profile.", code=status.HTTP_403_FORBIDDEN)
        if not role and not (is_host or user.is_staff):
            return _errors("This account isn't linked to a host profile.", code=status.HTTP_403_FORBIDDEN)
        token, _ = Token.objects.get_or_create(user=user)
        body = _account_json(user, token)
        if role:
            body["role"] = role
        return Response(body)


class Logout(APIView):
    authentication_classes = [TokenAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request):
        Token.objects.filter(user=request.user).delete()
        return Response({"ok": True})


class Register(_Public):
    """Host sign-up, with the same checks as the website's /onboard/ form."""
    throttle_classes = [LoginThrottle]

    def post(self, request):
        if not PlatformSettings.load().allow_new_hosts:
            return _errors("New host sign-ups are paused at the moment. Please try again soon.",
                           code=status.HTTP_403_FORBIDDEN)
        d = request.data
        fields = {}
        full_name = str(d.get("fullName", "")).strip()[:255]
        phone = str(d.get("phone", "")).strip()[:30]
        username = str(d.get("username", "")).strip()[:150]
        password = str(d.get("password", ""))
        email = str(d.get("email", "")).strip()[:254]
        dest = Destination.objects.filter(is_active=True, slug=d.get("destination", "")).first() or \
            Destination.match(str(d.get("location", "")))
        location = dest.name if dest else str(d.get("location", "")).strip()[:100]
        language = str(d.get("language", "sn"))
        if language not in dict(LANGUAGE_CHOICES):
            language = "sn"
        payout_method = str(d.get("payoutMethod", "ecocash")).lower()
        if payout_method not in dict(PAYOUT_METHOD_CHOICES_OPERATOR):
            payout_method = "ecocash"
        if not d.get("acceptTerms"):
            fields["acceptTerms"] = "Please accept the host agreement and privacy policy."
        if not full_name:
            fields["fullName"] = "Enter your name or business name."
        if len("".join(c for c in phone if c.isdigit())) < 9:
            fields["phone"] = "Enter a phone number guests and the platform can reach."
        if not location:
            fields["location"] = "Choose where you host guests."
        if not username or User.objects.filter(username__iexact=username).exists():
            fields["username"] = "That username is taken. Try another."
        if email:
            try:
                validate_email(email)
            except ValidationError:
                fields["email"] = "Check the email address."
        try:
            password_validation.validate_password(password)
        except ValidationError as exc:
            fields["password"] = " ".join(exc.messages)
        if fields:
            return _errors(*fields.values(), field_errors=fields)

        with transaction.atomic():
            user = User.objects.create_user(username=username, password=password, email=email)
            Operator.objects.create(
                user=user, full_name=full_name, phone_number=phone, location=location, destination=dest,
                province=dest.province if dest else "", preferred_language=language,
                payout_number=str(d.get("payoutNumber", "")).strip()[:30] or phone, payout_method=payout_method,
                email=email, devolution_boost=dest.devolution_boost if dest else 1.0,
            )
            token = Token.objects.create(user=user)
        return Response(_account_json(user, token), status=status.HTTP_201_CREATED)


# ------------------------------------------------------------------- hosts
def listing_json(request, sf: Storefront) -> dict:
    if not sf.is_active:
        state = "draft"
    elif not sf.is_approved:
        state = "pending"
    else:
        state = "published"
    photos = [_abs(request, p) for p in sf.all_photos]
    n_bookings = getattr(sf, "n_bookings", None)
    if n_bookings is None:
        n_bookings = sf.bookings.filter(status__in=("confirmed", "completed")).count()
    return {
        "id": str(sf.pk),
        "title": sf.title,
        "location": sf.operator.destination.name if sf.operator.destination else sf.operator.location,
        "category": SERVICE_LABELS.get(sf.service_type, "Experience"),
        "serviceType": sf.service_type,
        "price": _money(sf.price),
        "status": state,
        "bookingsCount": n_bookings,
        "rating": float(sf.average_rating or 0),
        "reviewCount": sf.review_count,
        "description": sf.description,
        "highlights": sf.highlights_list,
        "duration": sf.duration,
        "maxGuests": sf.max_guests,
        "imageUrl": photos[0] if photos else None,
        "photos": photos,
    }


class HostMe(_Host):
    def get(self, request):
        op = self.operator(request)
        today = timezone.localdate()
        ledger = PayoutLedger.objects.filter(operator=op)
        month_start = today.replace(day=1)
        load = DecentralizationEngine().load_for(op.destination)
        split = SplitEngine().quote(Decimal("100.00"), "ecocash", op)
        return Response({
            "id": str(op.pk),
            "name": op.full_name,
            "location": op.destination.name if op.destination else op.location,
            "phone": op.phone_number,
            "email": op.email,
            "payoutMethod": op.payout_method,
            "payoutNumber": op.payout_number,
            "language": op.preferred_language,
            "verified": op.is_verified,
            "paidOut": _money(ledger.filter(status="paid").aggregate(t=Sum("amount"))["t"]),
            "awaiting": _money(ledger.filter(status__in=("pending", "batched")).aggregate(t=Sum("amount"))["t"]),
            "earnedThisMonth": _money(
                ledger.exclude(status="cancelled").filter(created_at__date__gte=month_start).aggregate(t=Sum("amount"))["t"]),
            "upcomingVisits": Booking.objects.filter(operator=op, status="confirmed", booking_date__gte=today).count(),
            "pendingBookings": Booking.objects.filter(operator=op, status="pending").count(),
            "crowd": load.level if load else None,
            "crowdPercent": load.pressure_pct if load else None,
            "keepPer100": _money(split.host_net),
        })

    def patch(self, request):
        """Update the host's name, contact details and payout wallet."""
        op = self.operator(request)
        d = request.data
        fields = {}
        if "fullName" in d:
            name = str(d.get("fullName", "")).strip()[:255]
            if not name:
                fields["fullName"] = "Enter your name or business name."
            op.full_name = name
        if "phone" in d:
            phone = str(d.get("phone", "")).strip()[:30]
            if len("".join(c for c in phone if c.isdigit())) < 9:
                fields["phone"] = "Enter a phone number guests and the platform can reach."
            op.phone_number = phone
        if "email" in d:
            email = str(d.get("email", "")).strip()[:254]
            if email:
                try:
                    validate_email(email)
                except ValidationError:
                    fields["email"] = "Check the email address."
            op.email = email
        if "payoutMethod" in d:
            method = str(d.get("payoutMethod", "")).lower()
            if method not in dict(PAYOUT_METHOD_CHOICES_OPERATOR):
                fields["payoutMethod"] = "Choose EcoCash, OneMoney or InnBucks."
            op.payout_method = method
        if "payoutNumber" in d:
            number = str(d.get("payoutNumber", "")).strip()[:30]
            if len("".join(c for c in number if c.isdigit())) < 9:
                fields["payoutNumber"] = "Enter the wallet number your money goes to."
            op.payout_number = number
        if fields:
            return _errors(*fields.values(), field_errors=fields)
        op.save()
        return self.get(request)


class HostListings(_Host):
    def get(self, request):
        op = self.operator(request)
        qs = op.storefronts.select_related("operator__destination").annotate(
            n_bookings=Count("bookings", filter=Q(bookings__status__in=("confirmed", "completed")), distinct=True),
        ).order_by("-is_active", "-created_at")
        return Response({"results": [listing_json(request, sf) for sf in qs]})

    def post(self, request):
        """Create a listing. Send `text` alone for a draft written from a description,
        or the fields (title, description, price…) to save it."""
        op = self.operator(request)
        d = request.data
        text = str(d.get("text", "")).strip()
        if text and not d.get("title"):
            if len(text) < 15:
                return _errors("Tell us a little more: what you offer, where, and the price.")
            s = generate_storefront_from_text(text)
            return Response({"draft": {
                "title": str(s.get("title", ""))[:150],
                "description": s.get("description", text),
                "serviceType": s.get("service_type", "other"),
                "highlights": [h.strip() for h in str(s.get("highlights", "")).split(",") if h.strip()],
                "price": _money(s.get("price", 15)),
                "text": text,
            }})
        fields = self._validate(d)
        if fields:
            return _errors(*fields.values(), field_errors=fields)
        sf = Storefront.objects.create(
            operator=op, raw_input_text=text or str(d.get("description", "")),
            is_approved=not PlatformSettings.load().require_listing_approval,
            **self._values(d),
        )
        sf.embedding = vectorize_text(sf.description)
        sf.save(update_fields=["embedding"])
        return Response(listing_json(request, sf), status=status.HTTP_201_CREATED)

    @staticmethod
    def _validate(d, partial=False) -> dict:
        fields = {}
        if not partial or "title" in d:
            if not str(d.get("title", "")).strip():
                fields["title"] = "Give your listing a title."
        if not partial or "description" in d:
            if not str(d.get("description", "")).strip():
                fields["description"] = "Add a description guests can read."
        if not partial or "price" in d:
            try:
                if Decimal(str(d.get("price", "0"))) <= 0:
                    raise InvalidOperation
            except (InvalidOperation, ValueError):
                fields["price"] = "Enter a price greater than zero."
        return fields

    @staticmethod
    def _values(d, partial=False) -> dict:
        out = {}
        if not partial or "title" in d:
            out["title"] = str(d.get("title", "")).strip()[:150]
        if not partial or "description" in d:
            out["description"] = str(d.get("description", "")).strip()
        if not partial or "price" in d:
            out["price"] = Decimal(str(d.get("price"))).quantize(Decimal("0.01"))
        if not partial or "serviceType" in d:
            st = str(d.get("serviceType", "other"))
            out["service_type"] = st if st in dict(SERVICE_TYPE_CHOICES) else "other"
        if not partial or "highlights" in d:
            h = d.get("highlights", "")
            out["highlights"] = (", ".join(str(x).strip() for x in h) if isinstance(h, list) else str(h))[:500]
        if not partial or "duration" in d:
            out["duration"] = str(d.get("duration", "")).strip()[:60]
        if not partial or "maxGuests" in d:
            try:
                out["max_guests"] = min(50, max(1, int(d.get("maxGuests", 8))))
            except (TypeError, ValueError):
                out["max_guests"] = 8
        return out


class HostListingDetail(_Host):
    def _get(self, request, pk):
        return get_object_or_404(Storefront.objects.select_related("operator__destination"), pk=pk,
                                 operator=self.operator(request))

    def get(self, request, pk):
        return Response(listing_json(request, self._get(request, pk)))

    def patch(self, request, pk):
        sf = self._get(request, pk)
        fields = HostListings._validate(request.data, partial=True)
        if fields:
            return _errors(*fields.values(), field_errors=fields)
        values = HostListings._values(request.data, partial=True)
        if "isActive" in request.data:
            values["is_active"] = bool(request.data.get("isActive"))
        for k, v in values.items():
            setattr(sf, k, v)
        sf.save()
        return Response(listing_json(request, sf))

    def delete(self, request, pk):
        sf = self._get(request, pk)
        if sf.bookings.exists():
            sf.is_active = False
            sf.save(update_fields=["is_active"])
            return Response({"deleted": False, "hidden": True,
                             "message": "Listing hidden. It has booking history, so it's kept for your records."})
        sf.delete()
        return Response({"deleted": True})


class HostListingPhotos(_Host):
    """Add photos to a listing (multipart field `photos`, one or more). The first
    photo of a listing without a main photo becomes its main photo."""

    def post(self, request, pk):
        from .frontend_views import _validate_upload
        sf = get_object_or_404(Storefront, pk=pk, operator=self.operator(request))
        files = request.FILES.getlist("photos") or request.FILES.getlist("photo")
        if not files:
            return _errors("Choose at least one photo.")
        for f in files:
            if err := _validate_upload(f, "image"):
                return _errors(err)
        files = list(files)
        if not sf.image_file:
            sf.image_file = files.pop(0)
        if files:
            existing = [x.strip() for x in sf.gallery_files.split(",") if x.strip()]
            paths = [default_storage.save(f"storefronts/gallery/{f.name}", f) for f in files[:12]]
            sf.gallery_files = ", ".join((existing + paths)[:16])
        sf.save()
        return Response(listing_json(request, sf))


class HostBookings(_Host):
    def get(self, request):
        op = self.operator(request)
        qs = Booking.objects.filter(operator=op).select_related("storefront", "payment").order_by("-created_at")[:200]
        return Response({"results": [
            {
                "id": str(b.pk),
                "reference": b.reference,
                "listingTitle": b.storefront.title if b.storefront else "",
                "guestName": b.tourist_name or b.guest_name or "Guest",
                "date": b.booking_date.isoformat() if b.booking_date else None,
                "guests": b.num_people,
                "amount": _money(b.total_amount),
                "status": b.status,
                "paymentStatus": getattr(getattr(b, "payment", None), "status", None),
            }
            for b in qs
        ]})


class HostCompleteBooking(_Host):
    def post(self, request, pk):
        b = get_object_or_404(Booking, pk=pk, operator=self.operator(request), status="confirmed")
        b.status = "completed"
        b.save(update_fields=["status"])
        return Response({"id": str(b.pk), "status": b.status})


class HostEarnings(_Host):
    def get(self, request):
        op = self.operator(request)
        ledger = PayoutLedger.objects.filter(operator=op).select_related("payment__booking__storefront").order_by("-created_at")
        totals = {row["status"]: row["t"] for row in ledger.values("status").annotate(t=Sum("amount"))}
        payments = Payment.objects.filter(booking__operator=op, status="success")
        agg = payments.aggregate(gross=Sum("gross_amount"), fees=Sum("platform_fee"), net=Sum("net_operator_amount"))
        return Response({
            "paidOut": _money(totals.get("paid")),
            "awaiting": _money((totals.get("pending") or 0) + (totals.get("batched") or 0)),
            "gross": _money(agg["gross"]),
            "fees": _money(agg["fees"]),
            "net": _money(agg["net"]),
            "results": [
                {
                    "id": e.transfer_reference or str(e.pk),
                    "date": (e.processed_at or e.created_at).isoformat(),
                    "amount": _money(e.amount),
                    "status": {"paid": "Paid out", "pending": "On its way", "batched": "On its way",
                               "failed": "Retrying", "cancelled": "Cancelled"}.get(e.status, e.status.title()),
                    "kind": e.kind,
                    "bookingsCount": 1,
                    "listingTitle": e.payment.booking.storefront.title
                    if e.payment and e.payment.booking and e.payment.booking.storefront else "",
                    "wallet": e.payout_phone[-4:] if e.payout_phone else "",
                }
                for e in ledger[:100]
            ],
        })


# ------------------------------------------------------------------- staff
class StaffOverview(_Staff):
    def get(self, request):
        today = timezone.localdate()
        month_start = today.replace(day=1)
        month_payments = Payment.objects.filter(status="success", paid_at__date__gte=month_start)
        engine = DecentralizationEngine()
        return Response({
            "hosts": Operator.objects.filter(is_active=True).count(),
            "unverifiedHosts": Operator.objects.filter(is_active=True, is_verified=False).count(),
            "liveListings": Storefront.objects.filter(is_active=True, is_approved=True).count(),
            "listingsAwaitingApproval": Storefront.objects.filter(is_active=True, is_approved=False).count(),
            "bookingsThisMonth": Booking.objects.filter(created_at__date__gte=month_start)
            .exclude(status="cancelled").count(),
            "grossThisMonth": _money(month_payments.aggregate(t=Sum("gross_amount"))["t"]),
            "feesThisMonth": _money(month_payments.aggregate(t=Sum("platform_fee"))["t"]),
            "failedPayouts": PayoutLedger.objects.filter(status="failed").count(),
            "destinations": [
                {"name": l.destination.name, "crowd": l.level, "percent": l.pressure_pct, "listings": l.listing_count}
                for l in engine.report()
            ],
            "approvals": [
                {"title": sf.title, "subtitle": f"{sf.operator.full_name} · listing awaiting approval", "kind": "listing",
                 "id": str(sf.pk)}
                for sf in Storefront.objects.filter(is_active=True, is_approved=False).select_related("operator")[:20]
            ] + [
                {"title": op.full_name, "subtitle": f"{op.location} · host not yet verified", "kind": "host",
                 "id": str(op.pk)}
                for op in Operator.objects.filter(is_active=True, is_verified=False)[:20]
            ],
        })


class StaffListings(_Staff):
    """Every listing, or only those waiting for approval (?status=pending)."""

    def get(self, request):
        qs = Storefront.objects.select_related("operator__destination").order_by("is_approved", "-created_at")
        state = request.GET.get("status", "")
        if state == "pending":
            qs = qs.filter(is_approved=False, is_active=True)
        elif state == "published":
            qs = qs.filter(is_approved=True, is_active=True)
        elif state == "draft":
            qs = qs.filter(is_active=False)
        rows = []
        for sf in qs[:300]:
            row = listing_json(request, sf)
            row["operatorName"] = sf.operator.full_name
            row["featured"] = sf.is_featured
            rows.append(row)
        return Response({"results": rows})


class StaffListingAction(_Staff):
    """approve, reject (hide), feature or toggle a listing, as the console does."""

    def post(self, request, pk):
        sf = get_object_or_404(Storefront.objects.select_related("operator__destination"), pk=pk)
        action = str(request.data.get("action", ""))
        if action == "approve":
            sf.is_approved, sf.is_active = True, True
        elif action == "reject":
            sf.is_approved, sf.is_active = False, False
        elif action == "feature":
            sf.is_featured = not sf.is_featured
        elif action == "toggle":
            sf.is_active = not sf.is_active
        else:
            return _errors("Unknown action.")
        sf.save(update_fields=["is_approved", "is_active", "is_featured"])
        row = listing_json(request, sf)
        row["operatorName"] = sf.operator.full_name
        row["featured"] = sf.is_featured
        return Response(row)


class StaffOperators(_Staff):
    def get(self, request):
        qs = Operator.objects.select_related("user").annotate(n=Count("storefronts")).order_by("full_name")
        return Response({"results": [
            {
                "id": str(op.pk),
                "businessName": op.full_name,
                "ownerName": op.user.username if op.user else "",
                "email": op.email or (op.user.email if op.user else ""),
                "location": op.location,
                "isPaused": not op.is_active,
                "isVerified": op.is_verified,
                "listingsCount": op.n,
            }
            for op in qs
        ]})


class StaffOperatorPause(_Staff):
    """Pause (deactivate) or restore a host, as the console's Accounts page does."""

    def post(self, request, pk):
        op = get_object_or_404(Operator, pk=pk)
        pause = bool(request.data.get("pause", True))
        with transaction.atomic():
            op.is_active = not pause
            op.save(update_fields=["is_active"])
            if pause:
                op.storefronts.update(is_active=False)
            if op.user_id:
                User.objects.filter(pk=op.user_id).update(is_active=not pause)
                if pause:
                    Token.objects.filter(user_id=op.user_id).delete()
        return Response({"id": str(op.pk), "isPaused": not op.is_active})
