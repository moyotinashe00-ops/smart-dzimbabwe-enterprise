"""
core/services/paynow_service.py

Wraps the `paynow` SDK. Falls back to a mock response when Paynow
credentials aren't configured, so local development works without
real sandbox access. Views should never call the SDK directly — all
Paynow calls and the commission split go through PaynowPaymentService.
"""
import importlib
import uuid
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db import transaction
from datetime import timedelta

from django.utils import timezone
from core.models import Payment, PayoutLedger
from core.engines.splits import SplitEngine, receipt_number_for

TWO_PLACES = Decimal("0.01")


def _instant_payout(operator):
    from core.engines.splits import PayoutService
    try:
        PayoutService().pay_operator(operator)
    except Exception:
        import logging
        logging.getLogger(__name__).exception("Instant payout failed; it will be retried by run_platform_tasks")


class PaynowServiceError(Exception):
    """Raised when Paynow itself reports an error (auth, hash mismatch, etc.)."""


class PaynowPaymentService:
    def __init__(self):
        self.integration_id = getattr(settings, "PAYNOW_INTEGRATION_ID", "")
        self.integration_key = getattr(settings, "PAYNOW_INTEGRATION_KEY", "")
        self.return_url = getattr(settings, "PAYNOW_RETURN_URL", "http://localhost:8000/payment/complete/")
        self.result_url = getattr(settings, "PAYNOW_RESULT_URL", "http://localhost:8000/api/payments/paynow-webhook/")
        self.commission_rate = getattr(settings, "PLATFORM_COMMISSION_PERCENTAGE", Decimal("0.08"))

        self._client = None
        if self.integration_id and self.integration_key:
            try:
                paynow_mod = importlib.import_module("paynow")
                Paynow = getattr(paynow_mod, "Paynow", None)
                if Paynow:
                    self._client = Paynow(
                        self.integration_id,
                        self.integration_key,
                        self.return_url,
                        self.result_url,
                    )
            except Exception:
                self._client = None  # falls back to mock mode below

    # ------------------------------------------------------------------
    @staticmethod
    def calculate_commission(gross_amount: Decimal) -> tuple[Decimal, Decimal]:
        if not isinstance(gross_amount, Decimal):
            gross_amount = Decimal(str(gross_amount))
        rate = getattr(settings, "PLATFORM_COMMISSION_PERCENTAGE", Decimal("0.08"))
        platform_fee = (gross_amount * rate).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
        net_operator_amount = (gross_amount - platform_fee).quantize(TWO_PLACES)
        return platform_fee, net_operator_amount

    @staticmethod
    def _quote(booking, method):
        amount = Decimal(str(booking.total_amount or Decimal("0.00")))
        if amount <= 0:
            raise PaynowServiceError("This booking has no amount to pay.")
        currency = booking.storefront.currency if booking.storefront else "USD"
        operator = booking.operator or (booking.storefront.operator if booking.storefront else None)
        q = SplitEngine().quote(amount, method, operator, currency)
        return q.gross, q.fees_total, q.host_net, currency

    @staticmethod
    def _generate_reference() -> str:
        return f"SDE-{uuid.uuid4().hex[:10].upper()}"

    # ------------------------------------------------------------------
    def initiate_web_payment(self, booking):
        amount, platform_fee, net_operator_amount, currency = self._quote(booking, "card")
        reference = self._generate_reference()
        email = booking.guest_email or "guest@smartdzimbabwe.co.zw"

        if self._client:
            try:
                paynow_payment = self._client.create_payment(reference, email)
                item_title = booking.storefront.title if booking.storefront else f"Booking #{booking.id}"
                paynow_payment.add(item_title, float(amount))
                response = self._client.send(paynow_payment)

                if not response.success:
                    raise PaynowServiceError(getattr(response, "errors", "Paynow rejected the payment request."))

                poll_url = response.poll_url
                redirect_url = response.redirect_url
            except Exception as e:
                if isinstance(e, PaynowServiceError):
                    raise
                raise PaynowServiceError(str(e))
        else:
            # Mock mode: keep the guest on our own pending page instead of
            # sending them to a fake path on Paynow's real live site.
            poll_url = f"http://localhost:8000/api/payments/mock-poll/{reference}/"
            redirect_url = f"/booking/{booking.id}/pending/"

        Payment.objects.filter(booking=booking, status__in=("pending", "failed")).delete()
        payment = Payment.objects.create(
            booking=booking,
            method="card",
            amount=amount,
            currency=currency,
            reference=reference,
            poll_url=poll_url,
            gross_amount=amount,
            platform_fee=platform_fee,
            net_operator_amount=net_operator_amount,
            status="pending",
        )
        return payment, redirect_url

    # ------------------------------------------------------------------
    def initiate_mobile_payment(self, booking, phone: str, channel: str):
        channel = channel.lower()
        if channel not in ("ecocash", "onemoney", "innbucks"):
            raise ValueError(f"Unsupported mobile channel: {channel}")

        amount, platform_fee, net_operator_amount, currency = self._quote(booking, channel)
        reference = self._generate_reference()
        email = booking.guest_email or "guest@smartdzimbabwe.co.zw"

        if self._client:
            try:
                paynow_payment = self._client.create_payment(reference, email)
                item_title = booking.storefront.title if booking.storefront else f"Booking #{booking.id}"
                paynow_payment.add(item_title, float(amount))
                response = self._client.send_mobile(paynow_payment, phone, channel)

                if not response.success:
                    raise PaynowServiceError(getattr(response, "errors", "Paynow rejected the mobile payment request."))

                poll_url = response.poll_url
                instructions = getattr(response, "instructions", f"Prompt sent to {phone} via {channel.capitalize()}.")
            except Exception as e:
                if isinstance(e, PaynowServiceError):
                    raise
                raise PaynowServiceError(str(e))
        else:
            poll_url = f"http://localhost:8000/api/payments/mock-poll/{reference}/"
            instructions = f"Mock prompt sent to {phone} via {channel.capitalize()}. (no real Paynow credentials configured)"

        Payment.objects.filter(booking=booking, status__in=("pending", "failed")).delete()
        payment = Payment.objects.create(
            booking=booking,
            method=channel,
            payer_phone=phone,
            amount=amount,
            currency=currency,
            reference=reference,
            poll_url=poll_url,
            gross_amount=amount,
            platform_fee=platform_fee,
            net_operator_amount=net_operator_amount,
            status="pending",
        )
        return payment, instructions

    # ------------------------------------------------------------------
    def check_payment_status(self, poll_url: str, payment=None):
        if self._client and poll_url:
            try:
                return self._client.check_transaction_status(poll_url)
            except Exception:
                pass

        # Mock mode: simulate a realistic ~10s wait for phone confirmation
        # before reporting success, instead of resolving instantly.
        class MockPollResult:
            def __init__(self, is_paid):
                self.paid = is_paid
                self.status = "Paid" if is_paid else "Created"

        if payment is not None:
            elapsed = (timezone.now() - payment.created_at).total_seconds()
            return MockPollResult(elapsed >= 10)

        return MockPollResult(True)

    # ------------------------------------------------------------------
    @transaction.atomic
    def confirm_payment_and_create_payout(self, payment: Payment, raw_payload: dict = None):
        """
        Idempotent: locks the row and no-ops if already 'success', so a
        duplicate IPN ping (or a duplicate manual call) can't create a
        second PayoutLedger entry for the same payment.
        """
        locked_payment = Payment.objects.select_for_update().get(pk=payment.pk)

        if locked_payment.status == "success":
            return PayoutLedger.objects.filter(payment=locked_payment).first()

        locked_payment.status = "success"
        locked_payment.paid_at = timezone.now()
        if raw_payload:
            locked_payment.raw_ipn_response = raw_payload
        locked_payment.save(update_fields=["status", "paid_at", "raw_ipn_response"] if raw_payload else ["status", "paid_at"])
        locked_payment.receipt_number = receipt_number_for(locked_payment)
        locked_payment.save(update_fields=["receipt_number"])
        SplitEngine().apply(locked_payment)

        booking = locked_payment.booking
        booking.status = "confirmed"
        booking.save(update_fields=["status"])

        operator = booking.operator or (booking.storefront.operator if booking.storefront else None)
        payout = None
        if operator and locked_payment.net_operator_amount:
            payout_phone = (
                getattr(operator, "payout_number", "")
                or getattr(operator, "phone_number", "")
            )
            payout_channel = (
                getattr(operator, "payout_method", "")
                or (locked_payment.method if locked_payment.method in ("ecocash", "onemoney", "innbucks") else "ecocash")
            )
            from core.models import PlatformSettings
            ps = PlatformSettings.load()
            hold_until = timezone.now() + timedelta(hours=ps.payout_hold_hours) if ps.payout_hold_hours else None
            payout, _created = PayoutLedger.objects.get_or_create(
                payment=locked_payment,
                kind="payout",
                defaults={
                    "next_attempt_at": hold_until,
                    "operator": operator,
                    "amount": locked_payment.net_operator_amount,
                    "payout_channel": payout_channel,
                    "payout_phone": payout_phone,
                    "status": "pending",
                },
            )
        self.send_payment_receipt(locked_payment)
        from core.notify import notify_new_booking
        transaction.on_commit(lambda: notify_new_booking(booking))
        if payout is not None:
            from core.models import PlatformSettings
            ps = PlatformSettings.load()
            if ps.instant_payouts and not ps.payout_hold_hours and ps.payout_provider != "manual":
                op = operator
                transaction.on_commit(lambda: _instant_payout(op))
        return payout

    @staticmethod
    def send_payment_receipt(payment: Payment):
        from core.receipts import send_receipt_email
        transaction.on_commit(lambda: send_receipt_email(payment.pk))

    # ------------------------------------------------------------------
    def mark_payment_failed(self, payment: Payment, raw_payload: dict = None):
        payment.status = "failed"
        if raw_payload:
            payment.raw_ipn_response = raw_payload
        payment.save(update_fields=["status", "raw_ipn_response"] if raw_payload else ["status"])

        booking = payment.booking
        booking.status = "cancelled"
        booking.save(update_fields=["status"])