"""
Payment Split Engine
====================

Divides every guest payment into exactly-balancing lines:

    gross = host net + community levy + processor fee + platform net

Rules
-----
* All maths happens in integer cents, so lines always sum to the gross —
  no rounding drift across thousands of bookings.
* **Commission is tiered by destination** (settings.SPLIT_POLICY). Hosts in
  remote and emerging circuits pay less, so the money side of the platform
  pushes in the same direction as the decentralization engine.
* **The community levy** funds local development in the host's area and is
  shown to guests on their receipt.
* **The platform absorbs processor fees** out of its commission. A host's
  take-home never changes with the guest's payment method, so the price an
  operator agrees to is the money they receive.
* Refunds are recorded as reversal lines, never by deleting history.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db import transaction
from datetime import timedelta

from django.utils import timezone

CENT = Decimal("0.01")

DEFAULT_POLICY = {
    "commission": {"hub": "0.08", "emerging": "0.065", "remote": "0.05", "default": "0.08"},
    "community_levy": "0.02",
    # Placeholder processor rates — set these to the rates on your Paynow contract.
    "processor_fee": {"card": "0.035", "bank": "0.035", "ecocash": "0.025", "onemoney": "0.025",
                      "innbucks": "0.025", "default": "0.03"},
    "min_payout": "5.00",
}


def policy() -> dict:
    """Live policy from Platform settings (editable by staff), falling back to env/defaults."""
    try:
        from core.models import PlatformSettings
        ps = PlatformSettings.load()
        return {
            "commission": {"hub": str(ps.commission_hub), "emerging": str(ps.commission_emerging),
                           "remote": str(ps.commission_remote), "default": str(ps.commission_default)},
            "community_levy": str(ps.community_levy),
            "processor_fee": {"card": str(ps.fee_card), "bank": str(ps.fee_card), "ecocash": str(ps.fee_ecocash),
                              "onemoney": str(ps.fee_onemoney), "innbucks": str(ps.fee_innbucks),
                              "default": str(ps.fee_card)},
            "min_payout": str(ps.min_payout),
        }
    except Exception:  # database not ready (e.g. during migrations)
        custom = getattr(settings, "SPLIT_POLICY", None) or {}
        merged = {**DEFAULT_POLICY, **custom}
        for key in ("commission", "processor_fee"):
            merged[key] = {**DEFAULT_POLICY[key], **custom.get(key, {})}
        return merged


def _cents(value: Decimal) -> int:
    return int((Decimal(value) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _pct_of(cents: int, rate: Decimal) -> int:
    return int((Decimal(cents) * rate).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _money(cents: int) -> Decimal:
    return (Decimal(cents) / 100).quantize(CENT)


@dataclass
class Line:
    party: str
    label: str
    rate: Decimal | None
    amount: Decimal

    @property
    def share_pct(self) -> float:
        return 0.0


@dataclass
class SplitQuote:
    gross: Decimal
    currency: str
    method: str
    tier: str
    commission_rate: Decimal
    levy_rate: Decimal
    processor_rate: Decimal
    lines: list[Line] = field(default_factory=list)

    def amount_for(self, party: str) -> Decimal:
        return sum((l.amount for l in self.lines if l.party == party), Decimal("0.00"))

    @property
    def host_net(self) -> Decimal:
        return self.amount_for("operator")

    @property
    def fees_total(self) -> Decimal:
        """Everything that is not the host's — what Payment.platform_fee stores."""
        return (self.gross - self.host_net).quantize(CENT)

    @property
    def host_share_pct(self) -> int:
        return int(round(self.host_net / self.gross * 100)) if self.gross else 0

    def as_bar(self) -> list[dict]:
        """Segments for a stacked bar, in display order."""
        out = []
        for line in self.lines:
            pct = float(line.amount / self.gross * 100) if self.gross else 0
            out.append({"party": line.party, "label": line.label, "amount": line.amount, "pct": round(max(pct, 0), 2)})
        return out


class SplitEngine:
    def __init__(self):
        self.policy = policy()

    def tier_for(self, operator) -> str:
        dest = getattr(operator, "destination", None) if operator else None
        return dest.tier if dest else "default"

    def quote(self, gross, method: str = "card", operator=None, currency: str = "USD") -> SplitQuote:
        gross = Decimal(str(gross)).quantize(CENT)
        tier = self.tier_for(operator)
        commission_rate = Decimal(self.policy["commission"].get(tier, self.policy["commission"]["default"]))
        levy_rate = Decimal(self.policy["community_levy"])
        processor_rate = Decimal(self.policy["processor_fee"].get(method, self.policy["processor_fee"]["default"]))

        g = _cents(gross)
        commission = _pct_of(g, commission_rate)
        levy = _pct_of(g, levy_rate)
        host = g - commission - levy
        processor = min(_pct_of(g, processor_rate), commission)
        platform = commission - processor

        dest = getattr(operator, "destination", None) if operator else None
        levy_label = f"Community levy · {dest.name}" if dest else "Community development levy"
        lines = [
            Line("operator", "Paid to your host", None, _money(host)),
            Line("community", levy_label, levy_rate, _money(levy)),
            Line("processor", "Payment processing", processor_rate, _money(processor)),
            Line("platform", "Smart Dzimbabwe platform", commission_rate, _money(platform)),
        ]
        assert sum(l.amount for l in lines) == gross, "split lines must balance"
        return SplitQuote(gross, currency, method, tier, commission_rate, levy_rate, processor_rate, lines)

    # ------------------------------------------------------------ persistence
    @transaction.atomic
    def apply(self, payment) -> SplitQuote:
        """(Re)write the split lines for a payment and keep its summary fields in step."""
        from core.models import SplitLine

        booking = payment.booking
        operator = booking.operator or (booking.storefront.operator if booking.storefront else None)
        gross = payment.gross_amount or payment.amount
        q = self.quote(gross, payment.method, operator, payment.currency)
        SplitLine.objects.filter(payment=payment, is_reversal=False).delete()
        SplitLine.objects.bulk_create([
            SplitLine(payment=payment, party=l.party, label=l.label, rate=l.rate, amount=l.amount)
            for l in q.lines
        ])
        payment.gross_amount = q.gross
        payment.platform_fee = q.fees_total
        payment.net_operator_amount = q.host_net
        payment.save(update_fields=["gross_amount", "platform_fee", "net_operator_amount"])
        return q

    @transaction.atomic
    def reverse(self, payment, reason: str = "Refund", fraction: Decimal = Decimal("1")) -> Decimal:
        """
        Record a refund of `fraction` of the payment as negative split lines (history is never deleted)
        and take the same fraction back from the host's payout. Returns the amount to send to the guest.
        """
        from core.models import PayoutLedger, SplitLine

        fraction = Decimal(fraction)
        originals = list(SplitLine.objects.filter(payment=payment, is_reversal=False))
        gross_c = _cents(payment.gross_amount or payment.amount)
        refund_c = _pct_of(gross_c, fraction)
        # Reverse each line pro rata; any rounding remainder lands on the host line.
        rev = {l.pk: _pct_of(_cents(l.amount), fraction) for l in originals}
        host_line = next((l for l in originals if l.party == "operator"), None)
        if host_line is not None:
            rev[host_line.pk] += refund_c - sum(rev.values())
        SplitLine.objects.bulk_create([
            SplitLine(payment=payment, party=l.party, label=f"{reason}: {l.label}", rate=l.rate,
                      amount=-_money(rev[l.pk]), is_reversal=True)
            for l in originals if rev[l.pk]
        ])

        host_back = _money(rev[host_line.pk]) if host_line is not None else Decimal("0.00")
        entry = PayoutLedger.objects.filter(payment=payment, kind="payout").first()
        if entry and host_back > 0:
            if entry.status in ("pending", "failed"):
                remaining = (entry.amount - host_back).quantize(CENT)
                if remaining <= 0:
                    entry.status, entry.amount = "cancelled", Decimal("0.00")
                else:
                    entry.amount = remaining
                entry.note = f"Reduced by {host_back} after a refund"
                entry.save(update_fields=["status", "amount", "note"])
            else:
                # Host already paid (or being paid): recover from their next payout.
                PayoutLedger.objects.create(
                    operator=entry.operator, payment=payment, amount=-host_back, kind="adjustment",
                    payout_channel=entry.payout_channel, payout_phone=entry.payout_phone, status="pending",
                    note=f"Refund to guest on {payment.booking.reference}",
                )

        payment.status = "refunded" if fraction >= 1 else "partially_refunded"
        payment.save(update_fields=["status"])
        return _money(refund_c)


def receipt_number_for(payment) -> str:
    year = (payment.paid_at or timezone.now()).year
    return f"RCT-{year}-{payment.pk:06d}"


# ---------------------------------------------------------------- payouts
class PayoutService:
    """
    Pays hosts their share.

    Automatic mode (default): as soon as a guest pays, the host's whole due balance —
    including any refund recoveries — is sent to their EcoCash / OneMoney / InnBucks
    wallet as one transfer through the configured gateway. Failures are retried with
    backoff by `python manage.py run_platform_tasks`.

    Manual mode: staff create a batch, send the money themselves and record references.
    """

    RETRY_MINUTES = [5, 15, 60, 180, 720]

    def __init__(self):
        from core.models import PlatformSettings
        self.settings = PlatformSettings.load()
        self.min_payout = self.settings.min_payout

    # ------------------------------------------------------------ queries
    def due_entries(self, operator=None):
        from django.db.models import Q
        from core.models import PayoutLedger

        now = timezone.now()
        qs = PayoutLedger.objects.filter(status__in=("pending", "failed")).filter(
            Q(next_attempt_at__isnull=True) | Q(next_attempt_at__lte=now))
        return qs.filter(operator=operator) if operator is not None else qs

    def pending_by_operator(self):
        from django.db.models import Count, Sum
        from core.models import PayoutLedger

        return (
            PayoutLedger.objects.filter(status__in=("pending", "failed"))
            .values("operator_id", "operator__full_name", "operator__payout_method", "operator__payout_number",
                    "operator__phone_number")
            .annotate(total=Sum("amount"), entries=Count("id"))
            .order_by("-total")
        )

    # ---------------------------------------------------------- automatic
    def pay_operator(self, operator):
        """Send everything currently due to one host as a single transfer. Returns the PayoutBatch or None."""
        import secrets
        from django.db.models import Sum
        from core.engines.gateways import get_gateway
        from core.models import PayoutBatch, PayoutLedger

        with transaction.atomic():
            entries = list(self.due_entries(operator).select_for_update())
            if not entries:
                return None
            total = sum((e.amount for e in entries), Decimal("0.00"))
            if total < self.min_payout or total <= 0:
                return None
            ref = f"PAY-{timezone.now():%Y%m%d}-{secrets.token_hex(3).upper()}"
            batch = PayoutBatch.objects.create(reference=ref, total_amount=total, entry_count=len(entries))
            ids = [e.pk for e in entries]
            PayoutLedger.objects.filter(pk__in=ids).update(status="processing", batch=batch, batch_reference=ref)

        channel = operator.payout_method or "ecocash"
        msisdn = operator.payout_number or operator.phone_number
        result = get_gateway(self.settings.payout_provider).send_payout(
            channel, msisdn, total, ref, f"Smart Dzimbabwe payout {ref}")

        now = timezone.now()
        qs = PayoutLedger.objects.filter(pk__in=ids)
        if result.ok:
            qs.update(status="paid", processed_at=now, transfer_reference=result.reference, last_error="",
                      payout_channel=channel, payout_phone=msisdn)
            batch.status, batch.processed_at = "paid", now
            batch.save(update_fields=["status", "processed_at"])
            from core.notify import notify_payout_sent
            transaction.on_commit(lambda: notify_payout_sent(operator, total, ref))
        elif result.status == "manual":
            qs.update(status="batched", last_error=result.message[:300])
            batch.status = "open"
            batch.save(update_fields=["status"])
        else:
            for e in entries:
                attempt = e.attempts + 1
                wait = self.RETRY_MINUTES[min(attempt - 1, len(self.RETRY_MINUTES) - 1)]
                PayoutLedger.objects.filter(pk=e.pk).update(
                    status="failed", attempts=attempt, last_error=result.message[:300], batch=None, batch_reference="",
                    next_attempt_at=now + timedelta(minutes=wait))
            batch.delete()
            return None
        return batch

    def run_due(self):
        """Pay every host with a due balance. Returns (paid_batches, skipped_or_failed)."""
        from core.models import Operator

        op_ids = set(self.due_entries().values_list("operator_id", flat=True))
        paid, other = 0, 0
        for op in Operator.objects.filter(pk__in=op_ids):
            if self.pay_operator(op):
                paid += 1
            else:
                other += 1
        return paid, other

    # ------------------------------------------------------------- manual
    @transaction.atomic
    def build_batch(self, user=None):
        import secrets
        from django.db.models import Sum
        from core.models import PayoutBatch, PayoutLedger

        # Lock the rows first, then add them up: PostgreSQL refuses FOR UPDATE together with GROUP BY.
        locked = list(
            PayoutLedger.objects.select_for_update().filter(status__in=("pending", "failed")).values_list("pk", flat=True)
        )
        pending = PayoutLedger.objects.filter(pk__in=locked)
        eligible_ops = [
            row["operator_id"]
            for row in pending.values("operator_id").annotate(total=Sum("amount"))
            if row["total"] >= self.min_payout and row["total"] > 0
        ]
        entries = pending.filter(operator_id__in=eligible_ops)
        if not entries.exists():
            return None
        ref = f"PAY-{timezone.now():%Y%m%d}-{secrets.token_hex(3).upper()}"
        total = entries.aggregate(t=Sum("amount"))["t"] or Decimal("0")
        count = entries.count()
        batch = PayoutBatch.objects.create(reference=ref, total_amount=total, entry_count=count, created_by=user)
        entries.update(status="batched", batch=batch, batch_reference=ref)
        return batch

    @staticmethod
    def transfers(batch):
        """One row per operator: what to send, where."""
        from django.db.models import Count, Sum

        return (
            batch.entries.values("operator_id", "operator__full_name", "payout_channel", "payout_phone", "status")
            .annotate(total=Sum("amount"), entries=Count("id"))
            .order_by("operator__full_name")
        )

    @transaction.atomic
    def mark_paid(self, batch, operator_id=None, transfer_reference: str = ""):
        qs = batch.entries.filter(status__in=("batched", "processing"))
        if operator_id:
            qs = qs.filter(operator_id=operator_id)
        qs.update(status="paid", processed_at=timezone.now(), transfer_reference=transfer_reference)
        remaining = batch.entries.filter(status__in=("batched", "processing")).exists()
        batch.status = "partial" if remaining else "paid"
        if not remaining:
            batch.processed_at = timezone.now()
        batch.save(update_fields=["status", "processed_at"])
        return batch
