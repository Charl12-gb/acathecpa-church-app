"""
Service layer for payments.

Includes :func:`has_completed_payment` which is used as the **payment gate**
by ``apps.enrollments.services.enroll_student_in_course`` (lazy import).
"""
from __future__ import annotations

import logging
import uuid
from datetime import timedelta
from typing import Optional

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from . import feexpay
from .models import Payment, PaymentMethod, PaymentStatus

logger = logging.getLogger(__name__)


def create_payment(
    user_id: int,
    course_id: Optional[int] = None,
    amount: float = 0.0,
    currency: str = "XOF",
    payment_method: Optional[str] = None,
    *,
    content_id: Optional[int] = None,
) -> Payment:
    if bool(course_id) == bool(content_id):
        raise ValueError("Exactly one of course_id / content_id must be provided.")
    return Payment.objects.create(
        user_id=user_id,
        course_id=course_id,
        content_id=content_id,
        amount=amount,
        currency=currency,
        payment_method=payment_method,
        status=PaymentStatus.PENDING,
        transaction_ref=f"TXN-{uuid.uuid4().hex[:12].upper()}",
    )


def confirm_payment(payment_id: int, user_id: int) -> Optional[Payment]:
    """Simulated checkout only (see views.ConfirmPaymentView)."""
    payment = Payment.objects.filter(pk=payment_id, user_id=user_id).first()
    if not payment:
        return None
    return _mark_completed(payment)


def fail_payment(payment_id: int, user_id: int) -> Optional[Payment]:
    payment = Payment.objects.filter(pk=payment_id, user_id=user_id).first()
    if not payment:
        return None
    if payment.status != PaymentStatus.PENDING:
        return payment
    payment.status = PaymentStatus.FAILED
    payment.save(update_fields=["status"])
    return payment


def get_payment_by_id(payment_id: int) -> Optional[Payment]:
    return (
        Payment.objects.filter(pk=payment_id)
        .select_related("course", "content")
        .first()
    )


def get_user_payments(user_id: int, skip: int = 0, limit: int = 50):
    qs = (
        Payment.objects.filter(user_id=user_id)
        .select_related("course", "content")
        .order_by("-created_at")
    )
    return list(qs[skip : skip + limit])


def has_completed_payment(user_id: int, course_id: int) -> bool:
    """Used by the enrollment service as a payment gate (course only)."""
    return Payment.objects.filter(
        user_id=user_id,
        course_id=course_id,
        status=PaymentStatus.COMPLETED,
    ).exists()


def has_completed_content_payment(user_id: int, content_id: int) -> bool:
    """Payment gate for premium articles/podcasts."""
    return Payment.objects.filter(
        user_id=user_id,
        content_id=content_id,
        status=PaymentStatus.COMPLETED,
    ).exists()


# --------------------------------------------------------------------------- #
# Completion (shared by the simulated checkout and FeexPay)
# --------------------------------------------------------------------------- #
def simulation_enabled() -> bool:
    return (
        settings.PAYMENT_PROVIDER == "simulation"
        and getattr(settings, "PAYMENT_SIMULATION_ALLOWED", False)
    )


def _mark_completed(payment: Payment) -> Payment:
    with transaction.atomic():
        locked = Payment.objects.select_for_update().get(pk=payment.pk)
        if locked.status != PaymentStatus.PENDING:
            return locked
        locked.status = PaymentStatus.COMPLETED
        locked.completed_at = timezone.now()
        locked.failure_reason = None
        locked.save(update_fields=["status", "completed_at", "failure_reason"])
    _after_completion(locked)
    return locked


def _mark_failed(payment: Payment, reason: str = "") -> Payment:
    with transaction.atomic():
        locked = Payment.objects.select_for_update().get(pk=payment.pk)
        if locked.status != PaymentStatus.PENDING:
            return locked
        locked.status = PaymentStatus.FAILED
        locked.failure_reason = (reason or "FAILED")[:128]
        locked.save(update_fields=["status", "failure_reason"])
    return locked


def _after_completion(payment: Payment) -> None:
    """A paid course: enrol the student right away (even if he closed the page)."""
    if not payment.course_id:
        return
    from apps.enrollments.services import enroll_student_in_course

    enroll_student_in_course(payment.course_id, payment.user_id)


# --------------------------------------------------------------------------- #
# FeexPay
# --------------------------------------------------------------------------- #
FAILURE_MESSAGES = {
    "LOW_BALANCE_OR_PAYEE_LIMIT_REACHED_OR_NOT_ALLOWED": "Solde insuffisant ou plafond atteint sur ce compte Mobile Money.",
    "PAYER_NOT_FOUND": "Ce numéro n'a pas de compte Mobile Money chez cet opérateur.",
    "INVALID_PHONE_NUMBER": "Numéro de téléphone invalide pour ce réseau.",
    "INVALID_SANDBOX_TEST_NUMBER": "Numéro de test invalide : en mode test, utilisez un numéro se terminant par 00 (succès), 01 (échec) ou 05 (validation différée).",
    "CHANNEL_NOT_AVAILABLE_IN_SANDBOX": "Ce réseau n'est pas disponible en mode test.",
    "UNREACHABLE": "Le service de paiement ne répond pas. Réessayez dans un instant.",
    "UNAUTHORIZED": "Le paiement en ligne est mal configuré. Contactez-nous.",
    "API_KEY_BLOCKED": "Le paiement en ligne est momentanément indisponible. Contactez-nous.",
    "AMOUNT_MISMATCH": "Le montant payé ne correspond pas au prix : paiement refusé.",
    "REFERENCE_MISMATCH": "La transaction ne correspond pas à cet achat : paiement refusé.",
    "CANCELLED": "Le paiement a été annulé.",
    "EXPIRED": "Le délai de paiement est dépassé.",
}


def failure_message(code: Optional[str]) -> Optional[str]:
    if not code:
        return None
    return FAILURE_MESSAGES.get(code.upper(), "Le paiement a échoué. Vous pouvez réessayer.")


class PaymentProviderError(Exception):
    """Raised when FeexPay refuses to start a payment; ``message`` is French."""

    def __init__(self, message: str, code: str = "PROVIDER_ERROR"):
        super().__init__(message)
        self.message = message
        self.code = code


def _split_name(name: str) -> tuple[str, str]:
    parts = (name or "").strip().split()
    if not parts:
        return "", ""
    if len(parts) == 1:
        return parts[0], parts[0]
    return parts[0], " ".join(parts[1:])


def _return_url(payment: Payment) -> str:
    return f"{settings.FRONTEND_URL.rstrip('/')}/paiement/retour?payment={payment.id}"


def start_feexpay_payment(
    payment: Payment,
    *,
    user,
    method: str,
    channel: Optional[str],
    phone_number: str,
    description: str,
) -> Payment:
    """
    Ask FeexPay to collect ``payment``. The answer is never trusted to mark the
    payment as paid: a SUCCESSFUL answer only triggers a status check.
    """
    first_name, last_name = _split_name(getattr(user, "name", "") or "")
    common = {
        "description": description,
        "callback_info": payment.transaction_ref,
        "first_name": first_name,
        "last_name": last_name,
        "email": getattr(user, "email", "") or "",
        "idempotency_key": str(uuid.uuid5(uuid.NAMESPACE_URL, payment.transaction_ref or str(payment.pk))),
    }
    return_url = _return_url(payment)

    payment.provider = "feexpay"
    payment.payment_method = method
    payment.channel = "card" if method == PaymentMethod.CARD else channel
    payment.phone_number = phone_number
    payment.save(update_fields=["provider", "payment_method", "channel", "phone_number"])

    try:
        if method == PaymentMethod.CARD:
            response = feexpay.request_card(
                amount=int(round(payment.amount)),
                currency=payment.currency,
                phone_number=phone_number,
                return_url=return_url,
                cancel_url=return_url,
                **common,
            )
        else:
            response = feexpay.request_mobile_money(
                channel=channel or "",
                amount=int(round(payment.amount)),
                phone_number=phone_number,
                return_url=return_url,
                cancel_url=return_url,
                **common,
            )
    except feexpay.FeexPayError as exc:
        logger.warning("FeexPay refused payment %s: %s (%s)", payment.pk, exc.code, exc)
        _mark_failed(payment, exc.code)
        raise PaymentProviderError(
            FAILURE_MESSAGES.get(exc.code.upper(), "Le paiement n'a pas pu être lancé. Vérifiez le numéro et réessayez."),
            code=exc.code,
        ) from None

    payment.provider_reference = response.get("reference") or None
    payment.payment_url = response.get("payment_url") or None
    payment.save(update_fields=["provider_reference", "payment_url"])

    status = str(response.get("status") or "").upper()
    if status in feexpay.FAILURE_STATUSES:
        return _mark_failed(payment, str(response.get("reason") or status))
    if status in feexpay.SUCCESS_STATUSES:
        return sync_payment(payment, force=True)
    return payment


# Do not query FeexPay more than once every few seconds for the same payment.
STATUS_CHECK_INTERVAL = timedelta(seconds=3)


def sync_payment(payment: Payment, *, force: bool = False) -> Payment:
    """Check a pending FeexPay payment against FeexPay's status API."""
    if payment.status != PaymentStatus.PENDING or payment.provider != "feexpay":
        return payment
    now = timezone.now()
    if not force and payment.last_checked_at and now - payment.last_checked_at < STATUS_CHECK_INTERVAL:
        return payment
    Payment.objects.filter(pk=payment.pk).update(last_checked_at=now)
    payment.last_checked_at = now

    try:
        if payment.provider_reference:
            data = feexpay.get_status(payment.provider_reference)
        elif payment.transaction_ref:
            data = feexpay.find_by_callback_info(payment.transaction_ref)
            if data.get("reference"):
                payment.provider_reference = data["reference"]
                payment.save(update_fields=["provider_reference"])
        else:
            return payment
    except feexpay.FeexPayError as exc:
        logger.warning("FeexPay status check failed for payment %s: %s", payment.pk, exc.code)
        return payment
    return apply_provider_status(payment, data)


def apply_provider_status(payment: Payment, data: dict) -> Payment:
    status = str(data.get("status") or "").upper()
    if status in feexpay.SUCCESS_STATUSES:
        try:
            paid_amount = int(round(float(data.get("amount"))))
        except (TypeError, ValueError):
            paid_amount = None
        if paid_amount is not None and paid_amount != int(round(payment.amount)):
            logger.error("FeexPay amount mismatch for payment %s: %s", payment.pk, data.get("amount"))
            return _mark_failed(payment, "AMOUNT_MISMATCH")
        callback_info = data.get("callback_info")
        if callback_info not in (None, "") and str(callback_info) != payment.transaction_ref:
            logger.error("FeexPay callback_info mismatch for payment %s", payment.pk)
            return _mark_failed(payment, "REFERENCE_MISMATCH")
        return _mark_completed(payment)
    if status in feexpay.FAILURE_STATUSES:
        return _mark_failed(payment, str(data.get("reason") or status))
    return payment


def handle_feexpay_webhook(payload: dict) -> Optional[Payment]:
    """The webhook only tells us *which* payment to re-check."""
    if not settings.FEEXPAY_SANDBOX and payload.get("env") == "sandbox":
        return None
    reference = payload.get("reference")
    callback_info = payload.get("callback_info")
    payment = None
    if reference:
        payment = Payment.objects.filter(provider_reference=reference).first()
    if payment is None and callback_info:
        payment = Payment.objects.filter(transaction_ref=str(callback_info)).first()
        if payment and reference and not payment.provider_reference:
            payment.provider_reference = reference
            payment.save(update_fields=["provider_reference"])
    if payment is None:
        return None
    return sync_payment(payment, force=True)
