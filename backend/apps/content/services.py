"""
Rules on articles and podcasts that involve their purchases.

A payment is never erased with its content (``Payment.content`` is PROTECT):
a content that was bought cannot be deleted, only moved back to draft. Nor is
a payment that may still take money: still pending at FeexPay, or failed on
our side without certainty (see payments.services.may_still_succeed).
"""
from __future__ import annotations

from typing import Optional

from django.db import transaction
from django.utils import timezone

from .models import Content

ALREADY_BOUGHT = "Ce contenu a déjà été acheté : il ne peut pas être supprimé. Vous pouvez le dépublier."
PURCHASE_IN_PROGRESS = (
    "Un achat de ce contenu est en cours de validation : il ne peut pas être supprimé pour le moment. "
    "Réessayez dans quelques minutes, ou dépubliez-le."
)
PURCHASE_UNCONFIRMED = (
    "Un achat de ce contenu attend encore la réponse du service de paiement : "
    "il ne peut pas être supprimé. Vous pouvez le dépublier."
)


def _may_take_money(payment) -> bool:
    """A FeexPay payment still pending, or failed without certainty."""
    from apps.payments import services as payments
    from apps.payments.models import PaymentStatus

    if payment.provider != "feexpay":
        return False
    return payment.status == PaymentStatus.PENDING or payments.may_still_succeed(payment)


def deletion_refusal(content: Content) -> Optional[str]:
    """Why ``content`` cannot be deleted, or None."""
    from apps.payments import services as payments
    from apps.payments.models import Payment, PaymentStatus

    attempts = Payment.objects.filter(content=content)
    if attempts.filter(status__in=[PaymentStatus.COMPLETED, PaymentStatus.REFUNDED]).exists():
        return ALREADY_BOUGHT
    recent_since = timezone.now() - payments.PENDING_REUSE_WINDOW
    for payment in attempts.filter(status__in=[PaymentStatus.PENDING, PaymentStatus.FAILED]).order_by("-created_at"):
        if payment.provider != "feexpay":
            # Simulated checkout (development): only a recent attempt counts.
            if payment.status == PaymentStatus.PENDING and payment.created_at >= recent_since:
                return PURCHASE_IN_PROGRESS
            continue
        if not _may_take_money(payment):
            continue
        # Ask FeexPay first (a status query, nothing else): the buyer may have
        # paid a moment ago, or the attempt may be settled as failed.
        payment = payments.sync_payment(payment, force=True)
        if payment.status == PaymentStatus.COMPLETED:
            return ALREADY_BOUGHT
        if _may_take_money(payment):
            # Whatever its age: FeexPay may still report it paid.
            return PURCHASE_IN_PROGRESS if payment.created_at >= recent_since else PURCHASE_UNCONFIRMED
    return None


def delete_content(content: Content) -> None:
    """
    Delete a content that nobody bought (see deletion_refusal). Its failed or
    abandoned purchase attempts, which moved no money, go with it. A payment
    that may still take money stays: PROTECT then stops the deletion
    (ProtectedError), for instance if a purchase started meanwhile.
    """
    from apps.payments.models import Payment, PaymentStatus

    with transaction.atomic():
        attempts = Payment.objects.select_for_update().filter(content=content).exclude(
            status__in=[PaymentStatus.COMPLETED, PaymentStatus.REFUNDED]
        )
        dead = [payment.pk for payment in attempts if not _may_take_money(payment)]
        Payment.objects.filter(pk__in=dead).delete()
        content.delete()
