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
from django.db import models, transaction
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
    ai_plan_id: Optional[int] = None,
    **provider_fields,
) -> Payment:
    """``provider_fields``: provider, channel, phone_number (FeexPay)."""
    if sum(1 for target in (course_id, content_id, ai_plan_id) if target) != 1:
        raise ValueError("Indiquez soit un cours, soit un contenu, soit un abonnement (un seul).")
    with transaction.atomic():
        payment = Payment.objects.create(
            user_id=user_id,
            course_id=course_id,
            content_id=content_id,
            ai_plan_id=ai_plan_id,
            amount=amount,
            currency=currency,
            payment_method=payment_method,
            status=PaymentStatus.PENDING,
            transaction_ref=f"TXN-{uuid.uuid4().hex[:12].upper()}",
            **provider_fields,
        )
        if ai_plan_id:
            # Crédits et durée figés au moment de l'achat, activés au paiement réussi.
            from apps.ai_assist.credits import prepare_batch

            prepare_batch(payment, payment.ai_plan)
    return payment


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
        .select_related("course", "content", "ai_plan", "ai_credit_batch")
        .first()
    )


def get_user_payments(user_id: int, skip: int = 0, limit: int = 50):
    qs = (
        Payment.objects.filter(user_id=user_id)
        .select_related("course", "content", "ai_plan", "ai_credit_batch")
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


def may_still_succeed(payment: Payment) -> bool:
    """
    Failed on our side without certainty: the start request may have reached
    FeexPay (no answer, unreadable answer, server error) or we closed it as
    expired. FeexPay may still report it paid: the money is then recorded.
    """
    return (
        payment.status == PaymentStatus.FAILED
        and payment.provider == "feexpay"
        and _is_uncertain(payment.failure_reason)
    )


def _is_uncertain(reason: Optional[str]) -> bool:
    reason = (reason or "").upper()
    return reason in UNCERTAIN_FAILURES or reason.startswith("HTTP_5")


def _final_reason(data: dict, status: str) -> str:
    """Why FeexPay says a payment failed: final, never one of our uncertain codes."""
    reason = str(data.get("reason") or status)
    return f"FEEXPAY_{reason}" if _is_uncertain(reason) else reason


def _mark_completed(payment: Payment, *, reopen: bool = False) -> Payment:
    with transaction.atomic():
        locked = Payment.objects.select_for_update().get(pk=payment.pk)
        if locked.status != PaymentStatus.PENDING and not (reopen and may_still_succeed(locked)):
            return locked
        locked.status = PaymentStatus.COMPLETED
        locked.completed_at = timezone.now()
        locked.failure_reason = None
        locked.save(update_fields=["status", "completed_at", "failure_reason"])
    _after_completion(locked)
    return locked


def _mark_failed(payment: Payment, reason: str = "", *, settle: bool = False) -> Payment:
    """``settle``: FeexPay's final answer also settles a payment failed without certainty."""
    with transaction.atomic():
        locked = Payment.objects.select_for_update().get(pk=payment.pk)
        if locked.status != PaymentStatus.PENDING and not (settle and may_still_succeed(locked)):
            return locked
        locked.status = PaymentStatus.FAILED
        locked.failure_reason = (reason or "FAILED")[:128]
        locked.save(update_fields=["status", "failure_reason"])
    return locked


def _reopen(payment: Payment) -> Payment:
    """FeexPay still waits for the buyer: the payment is pending again."""
    with transaction.atomic():
        locked = Payment.objects.select_for_update().get(pk=payment.pk)
        if may_still_succeed(locked):
            locked.status = PaymentStatus.PENDING
            locked.failure_reason = None
            locked.save(update_fields=["status", "failure_reason"])
    return locked


def _after_completion(payment: Payment) -> None:
    """
    A paid course: enrol the student right away (even if he closed the page),
    and even if the course was unpublished meanwhile: he paid for it.
    A paid AI plan: its credits become usable (once, see activate_purchase).
    """
    if payment.ai_plan_id:
        from apps.ai_assist.credits import activate_purchase

        try:
            activate_purchase(payment)
        except Exception:  # the payment stays recorded: credits granted by hand
            logger.exception("Payment %s completed but the AI credits were not activated", payment.pk)
        return
    if not payment.course_id:
        return
    from apps.enrollments.services import enroll_student_in_course

    try:
        result = enroll_student_in_course(payment.course_id, payment.user_id, allow_unpublished=True)
    except Exception:  # the payment stays recorded: the academy enrols him by hand
        logger.exception("Payment %s completed but the enrolment failed", payment.pk)
        return
    if isinstance(result, str) and result != "AlreadyEnrolled":
        logger.error(
            "Payment %s completed but the enrolment failed: %s (user %s, course %s)",
            payment.pk, result, payment.user_id, payment.course_id,
        )


# --------------------------------------------------------------------------- #
# FeexPay
# --------------------------------------------------------------------------- #
SERVICE_DOWN = "Le service de paiement ne répond pas pour le moment. Réessayez dans quelques minutes."
NUMBER_REFUSED = "Ce numéro a été refusé. Vérifiez le numéro et le réseau choisis, puis réessayez."
START_FAILED = "Le paiement n'a pas pu être lancé. Réessayez dans quelques minutes."

# Start errors after which FeexPay may have received the request anyway, and
# payments we closed ourselves as expired (see may_still_succeed).
UNCERTAIN_FAILURES = {"UNREACHABLE", "BAD_RESPONSE", "EXPIRED"}

FAILURE_MESSAGES = {
    "LOW_BALANCE_OR_PAYEE_LIMIT_REACHED_OR_NOT_ALLOWED": "Solde insuffisant ou plafond atteint sur ce compte Mobile Money.",
    "PAYER_NOT_FOUND": "Ce numéro n'a pas de compte Mobile Money chez cet opérateur.",
    "INVALID_PHONE_NUMBER": "Numéro de téléphone invalide pour ce réseau.",
    "INVALID_SANDBOX_TEST_NUMBER": f"Numéro de test invalide : en mode test, utilisez un numéro {feexpay.SANDBOX_TEST_NUMBERS}.",
    "CHANNEL_NOT_AVAILABLE_IN_SANDBOX": "Ce réseau n'est pas disponible en mode test.",
    "UNREACHABLE": SERVICE_DOWN,
    "BAD_RESPONSE": SERVICE_DOWN,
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
    code = code.upper().removeprefix("FEEXPAY_")
    if code.startswith("HTTP_5"):
        return SERVICE_DOWN
    return FAILURE_MESSAGES.get(code, "Le paiement a échoué. Vous pouvez réessayer.")


def start_error_message(code: str) -> str:
    """Why FeexPay refused to start a payment, without blaming the number by mistake."""
    code = (code or "").upper()
    if code in FAILURE_MESSAGES:
        return FAILURE_MESSAGES[code]
    if code.startswith("HTTP_5"):
        return SERVICE_DOWN
    if any(word in code for word in ("PHONE", "NUMBER", "PAYER", "MSISDN")):
        return NUMBER_REFUSED
    return START_FAILED


def is_service_down(code: str) -> bool:
    code = (code or "").upper()
    return code in {"UNREACHABLE", "BAD_RESPONSE"} or code.startswith("HTTP_5")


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
        raise PaymentProviderError(start_error_message(exc.code), code=exc.code) from None

    payment.provider_reference = response.get("reference") or None
    payment.payment_url = response.get("payment_url") or None
    payment.save(update_fields=["provider_reference", "payment_url"])

    status = str(response.get("status") or "").upper()
    if status in feexpay.FAILURE_STATUSES:
        return _mark_failed(payment, _final_reason(response, status))
    if status in feexpay.SUCCESS_STATUSES:
        return sync_payment(payment, force=True)
    return payment


# Do not query FeexPay more than once every few seconds for the same payment.
STATUS_CHECK_INTERVAL = timedelta(seconds=3)


def sync_payment(payment: Payment, *, force: bool = False) -> Payment:
    """
    Check a pending FeexPay payment against FeexPay's status API. A forced check
    (webhook, new purchase attempt) also looks again at a payment that failed
    without certainty (see may_still_succeed).
    """
    if payment.provider != "feexpay" or not feexpay.is_configured():
        return payment
    if payment.status != PaymentStatus.PENDING and not (force and may_still_succeed(payment)):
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
        except (TypeError, ValueError, OverflowError):
            paid_amount = None
        callback_info = data.get("callback_info")
        if paid_amount is None or callback_info in (None, ""):
            # The answer comes from FeexPay itself, asked by the platform with
            # the reference FeexPay gave for this very payment: a missing field
            # is logged, not held against the buyer. The sandbox could not
            # confirm that the status API always returns both, and refusing
            # would leave every real payment pending.
            logger.warning("FeexPay success without amount or callback_info for payment %s", payment.pk)
        if paid_amount is not None and paid_amount != int(round(payment.amount)):
            logger.error("FeexPay amount mismatch for payment %s: %s", payment.pk, data.get("amount"))
            return _mark_failed(payment, "AMOUNT_MISMATCH", settle=True)
        if callback_info not in (None, "") and str(callback_info) != payment.transaction_ref:
            logger.error("FeexPay callback_info mismatch for payment %s", payment.pk)
            return _mark_failed(payment, "REFERENCE_MISMATCH", settle=True)
        return _mark_completed(payment, reopen=True)
    if status in feexpay.FAILURE_STATUSES:
        return _mark_failed(payment, _final_reason(data, status), settle=True)
    if status and may_still_succeed(payment):
        return _reopen(payment)
    return payment


# --------------------------------------------------------------------------- #
# One purchase, one debit
# --------------------------------------------------------------------------- #
# A Mobile Money request waits a few minutes on the buyer's phone, a FeexPay
# payment page stays open about as long: within this window a new attempt for
# the same purchase reuses the pending payment instead of charging twice.
PENDING_REUSE_WINDOW = timedelta(minutes=10)


def _target_filter(course_id: Optional[int], content_id: Optional[int], ai_plan_id: Optional[int] = None) -> dict:
    if course_id:
        return {"course_id": course_id}
    if content_id:
        return {"content_id": content_id}
    return {"ai_plan_id": ai_plan_id}


def _attempts(user_id: int, course_id: Optional[int], content_id: Optional[int], ai_plan_id: Optional[int] = None):
    return Payment.objects.filter(user_id=user_id, **_target_filter(course_id, content_id, ai_plan_id))


def refresh_attempts(
    user_id: int,
    *,
    course_id: Optional[int] = None,
    content_id: Optional[int] = None,
    ai_plan_id: Optional[int] = None,
) -> None:
    """
    Before a new attempt to buy a course or a content: ask FeexPay again about
    the buyer's earlier attempts (still pending, or failed lately without
    certainty). Network calls (up to the FeexPay timeout each): never made
    under the buyer's lock (see open_payment).
    """
    recent_since = timezone.now() - PENDING_REUSE_WINDOW
    attempts = _attempts(user_id, course_id, content_id, ai_plan_id).filter(
        models.Q(status=PaymentStatus.PENDING)
        | models.Q(status=PaymentStatus.FAILED, created_at__gte=recent_since)
    ).order_by("-created_at")
    for payment in attempts:
        if payment.status == PaymentStatus.FAILED and not may_still_succeed(payment):
            continue
        sync_payment(payment, force=True)


def open_payment(
    user_id: int,
    *,
    course_id: Optional[int] = None,
    content_id: Optional[int] = None,
    ai_plan_id: Optional[int] = None,
) -> Optional[Payment]:
    """
    Under the buyer's lock, after refresh_attempts, from the database only:
    a payment already paid, or the most recent one still waiting for the buyer,
    or None (a new payment may start). Older payments still pending are closed
    as expired (FeexPay may still report them paid: see may_still_succeed).
    An AI plan may be bought again and again: a paid one is never reused,
    only an attempt still waiting for the buyer.
    """
    attempts = _attempts(user_id, course_id, content_id, ai_plan_id)
    if not ai_plan_id:
        paid = attempts.filter(status=PaymentStatus.COMPLETED).order_by("-completed_at").first()
        if paid:
            return paid
    recent_since = timezone.now() - PENDING_REUSE_WINDOW
    waiting = None
    for payment in attempts.filter(status=PaymentStatus.PENDING).order_by("-created_at"):
        if payment.created_at >= recent_since:
            waiting = waiting or payment
        else:
            _mark_failed(payment, "EXPIRED")
    return waiting


def same_request(payment: Payment, *, method: str, channel: Optional[str], phone_number: str) -> bool:
    """The pending payment was started with the same means of payment."""
    expected_channel = "card" if method == PaymentMethod.CARD else channel
    return (
        payment.payment_method == method
        and (payment.channel or None) == (expected_channel or None)
        and (payment.phone_number or "") == (phone_number or "")
    )


def display_phone(payment: Payment) -> str:
    """« +229 01 97 00 00 00 » from the stored « 2290197000000 »."""
    digits = payment.phone_number or ""
    dial_code = feexpay.MOBILE_CHANNELS.get(payment.channel or "", {}).get("dial_code", "")
    if not dial_code or not digits.startswith(dial_code):
        return f"+{digits}"
    local = digits[len(dial_code):]
    pairs = [local[i:i + 2] for i in range(0, len(local), 2)]
    return f"+{dial_code} {' '.join(pairs)}"


def pending_message(payment: Payment) -> str:
    """Why a new attempt is refused while an earlier one waits for the buyer."""
    if payment.payment_url or payment.channel == "card":
        return (
            "Un paiement pour cet achat est déjà en cours sur la page de paiement FeexPay. "
            "Terminez-le, ou réessayez dans quelques minutes."
        )
    number = f" sur le {display_phone(payment)}" if payment.phone_number else ""
    return (
        f"Une demande de paiement pour cet achat attend déjà votre validation{number}. "
        "Validez-la sur ce téléphone, ou réessayez dans quelques minutes."
    )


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
