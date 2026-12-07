"""
Money-out gateways: host payouts and guest refunds.

Paynow collects money but its SDK has no payout or refund call, so sending
money *out* goes through one of these adapters, chosen in Platform settings:

  mock     Simulated transfers for development and demos. A wallet number
           ending in 0000 fails, so retry handling can be exercised.
  manual   Nothing is sent automatically; staff send the money and record the
           transfer reference in the admin console.
  ecocash  EcoCash Open API (developers.ecocash.co.zw) via the `ecocash` Python
           client. Refunds go back to the payer's wallet. Payouts to hosts need
           EcoCash's bulk-disbursement product enabled on your merchant account.
           Requires ECOCASH_APP_ID, ECOCASH_API_KEY, ECOCASH_MERCHANT_CODE.
  http     A payment aggregator with payout and refund endpoints (several Zimbabwean
           aggregators offer these). Configure MONEY_OUT_API_URL and
           MONEY_OUT_API_KEY; the request/response shape is in HttpGateway below.

Every adapter returns a TransferResult and never raises for a declined
transfer, so callers can record the outcome and retry later.
"""
from __future__ import annotations

import json
import logging
import secrets
import urllib.error
import urllib.request
from dataclasses import dataclass
from decimal import Decimal

from django.conf import settings

logger = logging.getLogger(__name__)


@dataclass
class TransferResult:
    ok: bool
    status: str                  # "sent", "manual", "failed"
    reference: str = ""
    message: str = ""


def normalise_msisdn(number: str) -> str:
    """'077 123 4567' / '+263771234567' / '0771234567' -> '263771234567'."""
    digits = "".join(ch for ch in (number or "") if ch.isdigit())
    if digits.startswith("00"):
        digits = digits[2:]
    if digits.startswith("0") and len(digits) == 10:
        digits = "263" + digits[1:]
    elif len(digits) == 9 and digits[0] == "7":
        digits = "263" + digits
    return digits


class BaseGateway:
    name = "base"

    def send_payout(self, channel: str, msisdn: str, amount: Decimal, reference: str, narration: str) -> TransferResult:
        raise NotImplementedError

    def refund(self, payment, amount: Decimal, reference: str, reason: str) -> TransferResult:
        raise NotImplementedError


class MockGateway(BaseGateway):
    name = "mock"

    def _sim(self, msisdn: str) -> TransferResult:
        if not msisdn:
            return TransferResult(False, "failed", message="No wallet number on file")
        if msisdn.endswith("0000"):
            return TransferResult(False, "failed", message="Simulated decline: wallet not registered")
        return TransferResult(True, "sent", reference="SIM" + secrets.token_hex(5).upper(), message="Simulated transfer")

    def send_payout(self, channel, msisdn, amount, reference, narration):
        return self._sim(normalise_msisdn(msisdn))

    def refund(self, payment, amount, reference, reason):
        if payment.method in ("card", "bank"):
            return TransferResult(True, "sent", reference="SIMCARD" + secrets.token_hex(4).upper(),
                                  message="Simulated card refund")
        return self._sim(normalise_msisdn(payment.payer_phone))


class ManualGateway(BaseGateway):
    name = "manual"

    def send_payout(self, channel, msisdn, amount, reference, narration):
        return TransferResult(False, "manual", message="Waiting for staff to send this payout")

    def refund(self, payment, amount, reference, reason):
        return TransferResult(False, "manual", message="Waiting for staff to send this refund")


class EcoCashGateway(BaseGateway):
    """EcoCash Open API through the community `ecocash` client (pip install ecocash)."""
    name = "ecocash"

    def __init__(self):
        try:
            from ecocash import EcoCash  # type: ignore
        except ImportError:  # pragma: no cover - optional dependency
            self.client = None
            self.error = "The `ecocash` package isn't installed"
            return
        cfg = {k: getattr(settings, k, "") for k in ("ECOCASH_APP_ID", "ECOCASH_API_KEY", "ECOCASH_MERCHANT_CODE")}
        if not all(cfg.values()):
            self.client, self.error = None, "EcoCash credentials are not configured"
            return
        self.client = EcoCash(app_id=cfg["ECOCASH_APP_ID"], api_key=cfg["ECOCASH_API_KEY"],
                              merchant_code=cfg["ECOCASH_MERCHANT_CODE"], app_name="Smart Dzimbabwe")
        self.error = ""

    def send_payout(self, channel, msisdn, amount, reference, narration):
        if channel != "ecocash":
            return TransferResult(False, "manual", message=f"{channel} payouts aren't available through EcoCash")
        # Host payouts (B2C) need EcoCash bulk disbursement on the merchant account; until it's enabled
        # they are queued for staff. Wire the bulk-disbursement call in here once EcoCash issues access.
        return TransferResult(False, "manual", message="EcoCash bulk disbursement not enabled — send manually")

    def refund(self, payment, amount, reference, reason):
        if payment.method != "ecocash":
            return TransferResult(False, "manual", message="Only EcoCash payments can be refunded through EcoCash")
        if not self.client:
            return TransferResult(False, "failed", message=self.error)
        try:
            res = self.client.refund(payment.paynow_reference or payment.reference, reference,
                                     normalise_msisdn(payment.payer_phone), float(amount), "Smart Dzimbabwe",
                                     payment.currency, reason[:60] or "Booking cancelled")
            if isinstance(res, dict):
                ok = str(res.get("status", "")).upper() in ("SUCCESS", "SUCCESSFUL", "COMPLETED", "OK")
                ref = str(res.get("transactionReference") or res.get("reference") or "")
            else:
                ok, ref = bool(res), ""
            return TransferResult(ok, "sent" if ok else "failed", reference=ref, message=str(res)[:280])
        except Exception as exc:  # network or API error
            logger.exception("EcoCash refund failed")
            return TransferResult(False, "failed", message=str(exc)[:280])


class HttpGateway(BaseGateway):
    """
    Generic aggregator adapter.

    POST {MONEY_OUT_API_URL}/payouts  {"reference","channel","msisdn","amount","currency","narration"}
    POST {MONEY_OUT_API_URL}/refunds  {"reference","payment_reference","channel","msisdn","amount","currency","reason"}
    Authorization: Bearer {MONEY_OUT_API_KEY}
    Expects JSON {"status": "success"|"pending"|"failed", "reference": "..."}
    """
    name = "http"

    def _post(self, path, body) -> TransferResult:
        base = getattr(settings, "MONEY_OUT_API_URL", "").rstrip("/")
        key = getattr(settings, "MONEY_OUT_API_KEY", "")
        if not base or not key:
            return TransferResult(False, "failed", message="MONEY_OUT_API_URL / MONEY_OUT_API_KEY not configured")
        req = urllib.request.Request(
            f"{base}{path}", data=json.dumps(body).encode(), method="POST",
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json", "Idempotency-Key": body["reference"]},
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read() or b"{}")
        except (urllib.error.URLError, ValueError) as exc:
            return TransferResult(False, "failed", message=str(exc)[:280])
        status = str(data.get("status", "")).lower()
        ok = status in ("success", "successful", "completed", "pending", "processing")
        return TransferResult(ok, "sent" if ok else "failed", reference=str(data.get("reference", "")),
                              message=str(data.get("message", ""))[:280])

    def send_payout(self, channel, msisdn, amount, reference, narration):
        return self._post("/payouts", {"reference": reference, "channel": channel, "msisdn": normalise_msisdn(msisdn),
                                       "amount": str(amount), "currency": "USD", "narration": narration[:60]})

    def refund(self, payment, amount, reference, reason):
        return self._post("/refunds", {"reference": reference, "payment_reference": payment.paynow_reference or payment.reference,
                                       "channel": payment.method, "msisdn": normalise_msisdn(payment.payer_phone),
                                       "amount": str(amount), "currency": payment.currency, "reason": reason[:60]})


GATEWAYS = {"mock": MockGateway, "manual": ManualGateway, "ecocash": EcoCashGateway, "http": HttpGateway}


def get_gateway(name: str) -> BaseGateway:
    return GATEWAYS.get(name, ManualGateway)()
