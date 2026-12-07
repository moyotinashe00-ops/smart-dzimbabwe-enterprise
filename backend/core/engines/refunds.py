"""
Cancellations and refunds.

Policy (editable in Platform settings):
  * Guest cancels >= full_refund_hours before the visit   -> 100% back
  * Guest cancels >= partial_refund_hours before the visit -> partial_refund_percent back
  * Later than that                                        -> no refund
  * Host or platform cancels                               -> always 100% back

A refund is sent straight back to the wallet that paid (EcoCash/OneMoney/InnBucks)
through the configured gateway. Card refunds go through the gateway too where it
supports them; otherwise they're queued for staff. Failed refunds retry with backoff
from `python manage.py run_platform_tasks`.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

CENT = Decimal("0.01")
RETRY_MINUTES = [5, 15, 60, 180, 720]


@dataclass
class RefundQuote:
    can_cancel: bool
    percent: int
    amount: Decimal
    paid: Decimal
    hours_before: float
    reason: str


def visit_start(booking) -> datetime:
    """Visits are treated as starting at 08:00 Harare time on the booking date."""
    tz = timezone.get_current_timezone()
    day = booking.booking_date or timezone.localdate()
    return timezone.make_aware(datetime.combine(day, time(8, 0)), tz)


def quote(booking, by: str = "guest") -> RefundQuote:
    from core.models import PlatformSettings

    payment = getattr(booking, "payment", None)
    paid = (payment.gross_amount or payment.amount) if payment and payment.status == "success" else Decimal("0.00")
    if booking.status in ("cancelled", "completed"):
        return RefundQuote(False, 0, Decimal("0.00"), paid, 0, _("This booking can no longer be cancelled."))
    hours = (visit_start(booking) - timezone.now()).total_seconds() / 3600
    if by == "guest" and hours < 0:
        return RefundQuote(False, 0, Decimal("0.00"), paid, hours, _("The visit date has passed."))
    if not paid:
        return RefundQuote(True, 0, Decimal("0.00"), paid, hours, _("Nothing has been paid, so nothing is refunded."))
    ps = PlatformSettings.load()
    percent = 100 if by in ("host", "admin", "system") else ps.refund_percent_for(hours)
    amount = (paid * percent / 100).quantize(CENT, rounding=ROUND_HALF_UP)
    if percent == 100:
        why = _("Full refund.")
    elif percent:
        why = _("%(pct)s%% refund — cancelled within %(h)s hours of the visit.") % {"pct": percent, "h": ps.full_refund_hours}
    else:
        why = _("No refund — cancelled within %(h)s hours of the visit.") % {"h": ps.partial_refund_hours}
    return RefundQuote(True, percent, amount, paid, hours, why)


def cancel_booking(booking, by: str = "guest", reason: str = ""):
    """Cancel a booking, reverse the split and queue (and normally send) the refund. Returns the Refund or None."""
    from core.engines.splits import SplitEngine
    from core.models import Booking, PlatformSettings, Refund

    with transaction.atomic():
        booking = Booking.objects.select_for_update(of=("self",)).select_related("storefront__operator").get(pk=booking.pk)
        q = quote(booking, by)
        if not q.can_cancel:
            raise ValueError(q.reason)
        booking.status = "cancelled"
        booking.cancelled_at = timezone.now()
        booking.cancelled_by = by
        booking.cancellation_reason = reason[:300]
        booking.save(update_fields=["status", "cancelled_at", "cancelled_by", "cancellation_reason"])

        payment = getattr(booking, "payment", None)
        refund = None
        if payment and payment.status == "success":
            fraction = Decimal(q.percent) / 100
            if q.percent:
                amount = SplitEngine().reverse(payment, reason="Refund", fraction=fraction)
            else:
                amount = Decimal("0.00")
            refund = Refund.objects.create(
                booking=booking, payment=payment, amount=amount, percent=q.percent, reason=reason[:300],
                requested_by=by, status="pending" if amount > 0 else "none", channel=payment.method,
                destination=payment.payer_phone if payment.method not in ("card", "bank") else "card",
            )
        elif payment and payment.status == "pending":
            payment.status = "failed"
            payment.save(update_fields=["status"])

        settings_ = PlatformSettings.load()
        from core.notify import notify_cancellation
        transaction.on_commit(lambda: notify_cancellation(booking, refund))
        if refund and refund.status == "pending" and settings_.auto_refunds:
            transaction.on_commit(lambda: process_refund(refund.pk))
    return refund


def process_refund(refund_pk: int):
    from core.engines.gateways import get_gateway
    from core.models import PlatformSettings, Refund

    with transaction.atomic():
        refund = Refund.objects.select_for_update(of=("self",)).select_related("payment", "booking").get(pk=refund_pk)
        if refund.status not in ("pending", "failed") or refund.amount <= 0:
            return refund
        refund.status = "processing"
        refund.save(update_fields=["status"])

    provider = PlatformSettings.load().refund_provider
    result = get_gateway(provider).refund(refund.payment, refund.amount, f"RFD-{refund.pk:06d}",
                                          refund.reason or "Booking cancelled")
    refund.gateway = provider
    refund.attempts += 1
    if result.ok:
        refund.status, refund.processed_at, refund.gateway_reference, refund.last_error = (
            "refunded", timezone.now(), result.reference, "")
        refund.save()
        from core.notify import notify_refund_sent
        notify_refund_sent(refund)
    elif result.status == "manual":
        refund.status, refund.last_error = "manual", result.message[:300]
        refund.save()
    else:
        refund.status, refund.last_error = "failed", result.message[:300]
        refund.save()
    return refund


def mark_refund_sent(refund, reference: str = ""):
    refund.status, refund.processed_at, refund.gateway_reference = "refunded", timezone.now(), reference[:100]
    refund.gateway = refund.gateway or "manual"
    refund.save(update_fields=["status", "processed_at", "gateway_reference", "gateway"])
    from core.notify import notify_refund_sent
    notify_refund_sent(refund)


def run_due_refunds() -> int:
    from core.models import Refund

    n = 0
    now = timezone.now()
    for r in Refund.objects.filter(status__in=("pending", "failed")):
        wait = RETRY_MINUTES[min(max(r.attempts - 1, 0), len(RETRY_MINUTES) - 1)] if r.attempts else 0
        last = r.processed_at or r.created_at
        if r.attempts and now < last + timedelta(minutes=wait * r.attempts):
            continue
        process_refund(r.pk)
        n += 1
    return n


def expire_unpaid_bookings() -> int:
    from core.models import Booking, PlatformSettings

    hold = PlatformSettings.load().unpaid_booking_hold_minutes
    cutoff = timezone.now() - timedelta(minutes=hold)
    stale = Booking.objects.filter(status="pending", created_at__lt=cutoff)
    n = 0
    for b in stale:
        p = getattr(b, "payment", None)
        if p and p.status == "pending":
            continue  # a payment prompt is still open; Paynow will tell us the outcome
        b.status, b.cancelled_at, b.cancelled_by = "cancelled", timezone.now(), "system"
        b.cancellation_reason = "Not paid in time"
        b.save(update_fields=["status", "cancelled_at", "cancelled_by", "cancellation_reason"])
        n += 1
    return n
