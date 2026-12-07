"""
Email and SMS notifications.

SMS goes through Africa's Talking when AT_USERNAME and AT_API_KEY are set; otherwise
messages are logged (NotificationLog) so they can be seen in the admin console.
Every message is logged either way. Nothing here ever raises into a request.
"""
import json
import logging
import urllib.parse
import urllib.request

from django.conf import settings
from django.core.mail import send_mail

logger = logging.getLogger(__name__)


def _log(channel, to, subject, body, status="sent", error=""):
    from core.models import NotificationLog
    try:
        NotificationLog.objects.create(channel=channel, to=to[:254], subject=subject[:200], body=body,
                                       status=status, error=error[:300])
    except Exception:  # pragma: no cover
        logger.exception("Could not log notification")


def send_sms(to: str, body: str) -> bool:
    from core.engines.gateways import normalise_msisdn
    from core.models import PlatformSettings

    if not to or not PlatformSettings.load().sms_notifications:
        return False
    msisdn = "+" + normalise_msisdn(to)
    user, key = getattr(settings, "AT_USERNAME", ""), getattr(settings, "AT_API_KEY", "")
    if not (user and key):
        _log("sms", msisdn, "", body, status="logged")
        return True
    host = "api.sandbox.africastalking.com" if user == "sandbox" else "api.africastalking.com"
    data = urllib.parse.urlencode({"username": user, "to": msisdn, "message": body[:459],
                                   **({"from": settings.AT_SENDER_ID} if getattr(settings, "AT_SENDER_ID", "") else {})}).encode()
    req = urllib.request.Request(f"https://{host}/version1/messaging", data=data,
                                 headers={"apiKey": key, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            json.loads(resp.read() or b"{}")
        _log("sms", msisdn, "", body)
        return True
    except Exception as exc:
        _log("sms", msisdn, "", body, status="failed", error=str(exc))
        return False


def send_email(to: str, subject: str, body: str) -> bool:
    if not to:
        return False
    try:
        send_mail(subject, body, None, [to], fail_silently=False)
        _log("email", to, subject, body)
        return True
    except Exception as exc:
        _log("email", to, subject, body, status="failed", error=str(exc))
        return False


def _host_contacts(operator):
    phone = operator.phone_number or operator.payout_number
    email = operator.email or (operator.user.email if operator.user_id and operator.user else "")
    return phone, email


# ------------------------------------------------------------------ events
def notify_new_booking(booking):
    op = booking.operator or booking.storefront.operator
    phone, email = _host_contacts(op)
    when = booking.booking_date.strftime("%d %b") if booking.booking_date else "a date to confirm"
    sms = (f"Smart Dzimbabwe: New booking {booking.reference} — {booking.guest_name}, {booking.num_people} guest(s), "
           f"{when}, {booking.storefront.title[:40]}. Paid ${booking.total_amount}.")
    send_sms(phone, sms)
    if email:
        send_email(email, f"New booking {booking.reference}", sms + "\n\nSee it in your host portal.")


def notify_payout_sent(operator, amount, reference):
    phone, _ = _host_contacts(operator)
    send_sms(phone, f"Smart Dzimbabwe: ${amount} sent to your {operator.get_payout_method_display() or 'wallet'}. Ref {reference}.")


def notify_cancellation(booking, refund):
    op = booking.operator or booking.storefront.operator
    phone, email = _host_contacts(op)
    send_sms(phone, f"Smart Dzimbabwe: Booking {booking.reference} for {booking.booking_date:%d %b} was cancelled "
                    f"by the {booking.get_cancelled_by_display().lower() or 'guest'}.")
    guest = booking.guest_email or booking.tourist_email
    if guest:
        lines = [f"Your booking {booking.reference} for {booking.storefront.title} has been cancelled."]
        if refund and refund.amount > 0:
            lines.append(f"A refund of ${refund.amount} ({refund.percent}%) is on its way to the account you paid with.")
        elif refund:
            lines.append("Under the cancellation policy no refund is due for this booking.")
        send_email(guest, f"Booking {booking.reference} cancelled", "\n\n".join(lines))


def notify_refund_sent(refund):
    b = refund.booking
    guest = b.guest_email or b.tourist_email
    if guest:
        send_email(guest, f"Refund sent for {b.reference}",
                   f"We've sent ${refund.amount} back to the account you paid with (ref {refund.gateway_reference or refund.pk}). "
                   "Mobile-money refunds usually arrive within minutes; card refunds can take 5–10 working days.")
    if b.guest_phone and refund.channel not in ("card", "bank"):
        send_sms(b.guest_phone, f"Smart Dzimbabwe: refund of ${refund.amount} for {b.reference} sent.")
