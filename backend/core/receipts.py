"""Receipt building, QR verification codes and receipt emails."""
import logging

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.urls import reverse

logger = logging.getLogger(__name__)


def site_url(path: str = "") -> str:
    base = getattr(settings, "SITE_URL", "http://localhost:8000").rstrip("/")
    return f"{base}{path}"


def qr_svg(data: str, scale: int = 3) -> str:
    """Inline SVG QR code (no external service — works offline and keeps guest data private)."""
    try:
        import segno
    except ImportError:  # pragma: no cover - optional dependency
        return ""
    qr = segno.make(data, error="m")
    return qr.svg_inline(scale=scale, dark="#0B2A20", light=None, border=0, omitsize=False)


def receipt_context(payment, request=None):
    from core.engines.splits import SplitEngine

    booking = payment.booking
    storefront = booking.storefront
    operator = booking.operator or (storefront.operator if storefront else None)
    lines = [l for l in payment.split_lines.all() if not l.is_reversal]
    if not lines:
        quote = SplitEngine().quote(payment.gross_amount or payment.amount, payment.method, operator, payment.currency)
        lines = quote.lines
    gross = payment.gross_amount or payment.amount
    host_line = next((l for l in lines if l.party == "operator"), None)
    host_pct = int(round(host_line.amount / gross * 100)) if (host_line and gross) else 0
    verify_path = reverse("receipt_verify", args=[payment.receipt_number]) if payment.receipt_number else ""
    verify_url = request.build_absolute_uri(verify_path) if (request and verify_path) else site_url(verify_path)
    return {
        "payment": payment,
        "booking": booking,
        "storefront": storefront,
        "operator": operator,
        "destination": getattr(operator, "destination", None),
        "split_lines": lines,
        "split_bar": [
            {"party": l.party, "label": l.label, "amount": l.amount,
             "pct": round(float(l.amount / gross * 100), 2) if gross else 0}
            for l in lines
        ],
        "host_pct": host_pct,
        "verify_url": verify_url,
        "qr_svg": qr_svg(verify_url) if verify_path else "",
        "unit_price": storefront.price if storefront else gross,
    }


def send_receipt_email(payment_pk: int) -> bool:
    from core.models import Payment

    try:
        payment = Payment.objects.select_related("booking__storefront__operator__destination").get(pk=payment_pk)
    except Payment.DoesNotExist:
        return False
    booking = payment.booking
    recipient = booking.guest_email or booking.tourist_email
    if not recipient:
        return False
    ctx = receipt_context(payment)
    ctx["receipt_url"] = site_url(reverse("receipt", args=[booking.reference])) if booking.reference else site_url()
    title = booking.storefront.title if booking.storefront else "your booking"
    subject = f"Your receipt for {title} · {payment.receipt_number or payment.reference}"
    try:
        msg = EmailMultiAlternatives(
            subject,
            render_to_string("core/emails/receipt.txt", ctx),
            None,
            [recipient],
        )
        msg.attach_alternative(render_to_string("core/emails/receipt.html", ctx), "text/html")
        msg.send(fail_silently=False)
        return True
    except Exception:
        logger.exception("Failed to send receipt for payment %s", payment.reference)
        return False
