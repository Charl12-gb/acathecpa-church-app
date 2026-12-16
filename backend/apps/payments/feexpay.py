"""
Minimal FeexPay REST client (https://docs.feexpay.me).

Only what the platform needs:

* ``request_mobile_money`` — POST /api/transactions/public/requesttopay/{channel}
  (USSD push on the customer's phone; Wave / Orange return a ``payment_url``);
* ``request_card``        — POST /api/transactions/public/requesttopay/init
  (returns a ``payment_url`` to redirect the customer to);
* ``get_status``          — GET  /api/transactions/public/single/status/{reference}
  — the ONLY source of truth used to mark a payment as paid;
* ``verify_webhook``      — HMAC (``x-feexpay-signature``) or Bearer check.

The official SDKs hard-code the production host, so the API is called directly
with a configurable base URL (sandbox: https://sandbox-api.feexpay.me).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import socket
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Optional

from django.conf import settings


# Mobile Money networks: FeexPay channel → label, country and dialling code.
MOBILE_CHANNELS: dict[str, dict[str, str]] = {
    "mtn": {"label": "MTN Mobile Money", "country": "BJ", "country_label": "Bénin", "dial_code": "229"},
    "moov": {"label": "Moov Money", "country": "BJ", "country_label": "Bénin", "dial_code": "229"},
    "celtiis_bj": {"label": "Celtiis Cash", "country": "BJ", "country_label": "Bénin", "dial_code": "229"},
    "togocom_tg": {"label": "Mixx by Yas (Togocom)", "country": "TG", "country_label": "Togo", "dial_code": "228"},
    "moov_tg": {"label": "Moov Money (Flooz)", "country": "TG", "country_label": "Togo", "dial_code": "228"},
    "mtn_ci": {"label": "MTN Mobile Money", "country": "CI", "country_label": "Côte d'Ivoire", "dial_code": "225"},
    "moov_ci": {"label": "Moov Money", "country": "CI", "country_label": "Côte d'Ivoire", "dial_code": "225"},
    "orange_ci": {"label": "Orange Money", "country": "CI", "country_label": "Côte d'Ivoire", "dial_code": "225"},
    "wave_ci": {"label": "Wave", "country": "CI", "country_label": "Côte d'Ivoire", "dial_code": "225"},
}

# Channels whose payment is finished on a FeexPay page (return_url needed).
REDIRECT_CHANNELS = {"orange_ci", "wave_ci"}

# Sandbox Mobile Money test numbers: the last two digits decide the outcome.
# Single source for the checkout notice and the "invalid test number" error.
SANDBOX_TEST_NUMBERS = (
    "se terminant par 00 (paiement accepté), 01 (paiement refusé) "
    "ou 05 (paiement accepté après quelques instants d'attente)"
)
SANDBOX_NOTICE = (
    "Paiement de test FeexPay : aucun argent réel n'est débité. "
    f"Utilisez un numéro de test {SANDBOX_TEST_NUMBERS}."
)

SUCCESS_STATUSES = {"SUCCESSFUL", "SUCCESS"}
FAILURE_STATUSES = {"FAILED", "CANCELLED", "CANCELED", "EXPIRED"}


class FeexPayError(Exception):
    """A call to FeexPay failed. ``code`` is FeexPay's error code when known."""

    def __init__(self, message: str, code: str = "PROVIDER_ERROR", status: Optional[int] = None):
        super().__init__(message)
        self.code = code
        self.status = status


def is_configured() -> bool:
    return bool(settings.FEEXPAY_API_KEY and settings.FEEXPAY_SHOP_ID)


def enabled_channels() -> list[str]:
    return [c for c in settings.FEEXPAY_CHANNELS if c in MOBILE_CHANNELS]


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def normalize_phone(phone: str, channel: str) -> str:
    """
    International number without "+" as FeexPay expects it ("22997000000").
    Accepts "+229 97 00 00 00", "0022997000000" or the local part "97000000"
    (the channel's dialling code is then added).
    """
    digits = re.sub(r"\D", "", phone or "")
    if digits.startswith("00"):
        digits = digits[2:]
    dial_code = MOBILE_CHANNELS.get(channel, {}).get("dial_code", "")
    if dial_code and not digits.startswith(dial_code):
        digits = dial_code + digits
    return digits


def clean_description(text: str) -> str:
    """FeexPay: at most 40 characters, letters / digits / spaces only."""
    decomposed = unicodedata.normalize("NFKD", text or "")
    ascii_text = decomposed.encode("ascii", "ignore").decode("ascii")
    cleaned = re.sub(r"[^A-Za-z0-9 ]", " ", ascii_text)
    return re.sub(r"\s+", " ", cleaned).strip()[:40]


def _request(
    method: str,
    path: str,
    payload: Optional[dict[str, Any]] = None,
    *,
    idempotency_key: Optional[str] = None,
) -> dict[str, Any]:
    url = f"{settings.FEEXPAY_BASE_URL}{path}"
    headers = {
        "Authorization": f"Bearer {settings.FEEXPAY_API_KEY}",
        "Accept": "application/json",
    }
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key

    request = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=settings.FEEXPAY_TIMEOUT_SECONDS) as resp:
            body = resp.read()
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            error = json.loads(raw or b"{}")
        except ValueError:
            error = {}
        code = str(error.get("code") or error.get("error") or f"HTTP_{exc.code}")
        if exc.code >= 500:
            # FeexPay (or its gateway) is failing: whatever the body says, it is
            # not the buyer's fault (see services.SERVICE_DOWN).
            code = f"HTTP_{exc.code}"
        message = str(error.get("message") or code)
        raise FeexPayError(message, code=code, status=exc.code) from None
    except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError) as exc:
        raise FeexPayError(str(exc), code="UNREACHABLE") from None

    try:
        result = json.loads(body or b"{}")
    except ValueError:
        raise FeexPayError("Réponse illisible du prestataire.", code="BAD_RESPONSE") from None
    if not isinstance(result, dict):
        raise FeexPayError("Réponse inattendue du prestataire.", code="BAD_RESPONSE")
    return result


# --------------------------------------------------------------------------- #
# API calls
# --------------------------------------------------------------------------- #
def request_mobile_money(
    *,
    channel: str,
    amount: int,
    phone_number: str,
    description: str,
    callback_info: str,
    first_name: str = "",
    last_name: str = "",
    email: str = "",
    return_url: str = "",
    cancel_url: str = "",
    idempotency_key: Optional[str] = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "shop": settings.FEEXPAY_SHOP_ID,
        "amount": int(amount),
        "phoneNumber": phone_number,
        "description": clean_description(description),
        "callback_info": callback_info,
    }
    if first_name:
        payload["first_name"] = first_name
    if last_name:
        payload["last_name"] = last_name
    if email:
        payload["email"] = email
    if channel in REDIRECT_CHANNELS:
        payload["return_url"] = return_url
        payload["cancel_url"] = cancel_url or return_url
    return _request(
        "POST",
        f"/api/transactions/public/requesttopay/{urllib.parse.quote(channel)}",
        payload,
        idempotency_key=idempotency_key,
    )


def request_card(
    *,
    amount: int,
    currency: str,
    description: str,
    callback_info: str,
    first_name: str,
    last_name: str,
    email: str,
    phone_number: str,
    return_url: str,
    cancel_url: str,
    idempotency_key: Optional[str] = None,
) -> dict[str, Any]:
    payload = {
        "shop": settings.FEEXPAY_SHOP_ID,
        "amount": str(int(amount)),
        "currency": currency or "XOF",
        "description": clean_description(description),
        "callback_info": callback_info,
        "first_name": first_name or "Client",
        "last_name": last_name or "ACATHECPA",
        "email": email,
        "phoneNumber": phone_number,
        "return_url": return_url,
        "cancel_url": cancel_url or return_url,
    }
    return _request(
        "POST",
        "/api/transactions/public/requesttopay/init",
        payload,
        idempotency_key=idempotency_key,
    )


def get_status(reference: str) -> dict[str, Any]:
    return _request(
        "GET",
        f"/api/transactions/public/single/status/{urllib.parse.quote(reference)}",
    )


def find_by_callback_info(callback_info: str) -> dict[str, Any]:
    """Fallback when the reference was lost (e.g. timeout on the first call)."""
    query = urllib.parse.urlencode({"by": "callback_info"})
    return _request(
        "GET",
        f"/api/transactions/public/single/status/{urllib.parse.quote(callback_info)}?{query}",
    )


# --------------------------------------------------------------------------- #
# Webhook
# --------------------------------------------------------------------------- #
WEBHOOK_TOLERANCE_SECONDS = 300


def webhook_auth_configured() -> bool:
    return bool(settings.FEEXPAY_WEBHOOK_SECRET or settings.FEEXPAY_WEBHOOK_TOKEN)


def verify_webhook(raw_body: bytes, headers) -> bool:
    """
    HMAC mode: ``x-feexpay-signature: v1=<hex>[,v1=<hex>]`` where
    hex = HMAC_SHA256(secret, "{timestamp}.{delivery_id}.{raw_body}").
    Bearer mode: ``Authorization: Bearer <FEEXPAY_WEBHOOK_TOKEN>``.

    Without FEEXPAY_WEBHOOK_SECRET or FEEXPAY_WEBHOOK_TOKEN the webhook is
    accepted in the sandbox only. In production it is refused: anyone could
    otherwise make the server query FeexPay at will. (A webhook never marks a
    payment as paid itself: it only triggers a status check.) Payments are then
    still checked when the buyer's page asks for them.
    """
    secret = settings.FEEXPAY_WEBHOOK_SECRET
    token = settings.FEEXPAY_WEBHOOK_TOKEN
    if secret:
        timestamp = headers.get("x-feexpay-timestamp", "")
        delivery_id = headers.get("x-feexpay-delivery-id", "")
        signatures = headers.get("x-feexpay-signature", "")
        try:
            if abs(time.time() - int(timestamp)) > WEBHOOK_TOLERANCE_SECONDS:
                return False
        except (TypeError, ValueError):
            return False
        signed = f"{timestamp}.{delivery_id}.".encode("utf-8") + raw_body
        expected = hmac.new(secret.encode("utf-8"), signed, hashlib.sha256).hexdigest()
        candidates = [
            part.strip()[3:] for part in signatures.split(",") if part.strip().startswith("v1=")
        ]
        return any(hmac.compare_digest(expected, c) for c in candidates)
    if token:
        return hmac.compare_digest(headers.get("Authorization", ""), f"Bearer {token}")
    return bool(settings.FEEXPAY_SANDBOX)
