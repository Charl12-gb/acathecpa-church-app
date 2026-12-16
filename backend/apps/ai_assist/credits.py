"""
Crédits de l'assistant IA : coûts, solde, activation des achats, débit et
remboursement.

- Solde = crédits restants des lots activés et non expirés.
- Débit AVANT l'appel à Claude, sous verrou ; on consomme d'abord les lots qui
  expirent le plus tôt. En cas d'échec, les crédits reviennent sur les mêmes lots.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from datetime import timezone as dt_timezone
from decimal import Decimal
from typing import Optional

from django.conf import settings
from django.db import models, transaction
from django.db.models import F
from django.utils import timezone

from config.academy_time import academy_localtime, academy_tz

from .models import (
    DEFAULT_COSTS,
    AIAction,
    AIActionCost,
    AICreditBatch,
    AIPlan,
    AIUsage,
    AIUsageStatus,
)

logger = logging.getLogger(__name__)

# Une demande « en cours » plus vieille que ceci a été interrompue (processus
# arrêté pendant l'appel) : ses crédits sont rendus.
STALE_PENDING_AFTER = timedelta(minutes=15)


# --------------------------------------------------------------------------- #
# Disponibilité
# --------------------------------------------------------------------------- #
def simulation_enabled() -> bool:
    """Réponses fictives (développement seulement : jamais si DEBUG est faux)."""
    return (
        settings.AI_PROVIDER == "simulation"
        and bool(getattr(settings, "AI_SIMULATION_ALLOWED", False))
        and bool(settings.DEBUG)
    )


def is_configured() -> bool:
    return simulation_enabled() or bool(settings.ANTHROPIC_API_KEY)


def photos_configured() -> bool:
    return bool(settings.PEXELS_API_KEY) or simulation_enabled()


def model_name() -> str:
    return (getattr(settings, "AI_MODEL", "") or "").strip() or "claude-opus-5-5"


# --------------------------------------------------------------------------- #
# Coûts
# --------------------------------------------------------------------------- #
def action_label(action: str) -> str:
    try:
        return AIAction(action).label
    except ValueError:
        return action


def costs() -> dict[str, int]:
    """Coût de chaque action : valeurs de l'administration, sinon celles du contrat."""
    values = {str(k): v for k, v in DEFAULT_COSTS.items()}
    for action, credits in AIActionCost.objects.values_list("action", "credits"):
        if action in values and credits >= 1:
            values[action] = credits
    return values


def cost_of(action: str) -> int:
    return max(1, costs()[action])


def actions_list() -> list[dict]:
    current = costs()
    return [
        {"action": choice.value, "label": choice.label, "credits": current[choice.value]}
        for choice in AIAction
    ]


# --------------------------------------------------------------------------- #
# Solde
# --------------------------------------------------------------------------- #
def _usable_batches(user_id: int, now=None):
    now = now or timezone.now()
    return AICreditBatch.objects.filter(
        user_id=user_id,
        activated_at__isnull=False,
        expires_at__gt=now,
        credits_remaining__gt=0,
    )


def balance(user_id: int) -> int:
    return _usable_batches(user_id).aggregate(total=models.Sum("credits_remaining"))["total"] or 0


def account(user) -> dict:
    refund_stale(user.id)
    now = timezone.now()
    batches = list(
        AICreditBatch.objects.filter(user_id=user.id, activated_at__isnull=False)
        .order_by("expires_at", "id")
    )
    usable = [b for b in batches if b.expires_at > now and b.credits_remaining > 0]
    next_expiry = None
    if usable:
        first = usable[0]
        next_expiry = {
            "credits": sum(b.credits_remaining for b in usable if b.expires_at == first.expires_at),
            "expires_at": first.expires_at,
        }
    current = costs()
    return {
        "configured": is_configured(),
        "photos_configured": photos_configured(),
        "balance": sum(b.credits_remaining for b in usable),
        "next_expiry": next_expiry,
        "batches": [
            {
                "id": b.id,
                "plan_name": b.plan_name,
                "credits_granted": b.credits_granted,
                "credits_remaining": b.credits_remaining,
                "purchased_at": b.activated_at,
                "expires_at": b.expires_at,
                "expired": b.expires_at <= now,
            }
            # Les plus récents d'abord (historique des achats).
            for b in sorted(batches, key=lambda b: (b.activated_at, b.id), reverse=True)
        ],
        "costs": current,
        "actions": [
            {"action": choice.value, "label": choice.label, "credits": current[choice.value]}
            for choice in AIAction
        ],
    }


# --------------------------------------------------------------------------- #
# Achat : lot préparé avec le paiement, activé quand il réussit
# --------------------------------------------------------------------------- #
def prepare_batch(payment, plan: AIPlan) -> AICreditBatch:
    """Valeurs de l'abonnement figées au moment de l'achat (crédits inactifs)."""
    batch, _ = AICreditBatch.objects.get_or_create(
        payment=payment,
        defaults={
            "user_id": payment.user_id,
            "plan": plan,
            "plan_name": plan.name,
            "price": int(round(payment.amount)),
            "validity_days": plan.validity_days,
            "credits_granted": plan.credits,
            "credits_remaining": 0,
        },
    )
    return batch


def expiry_for(start, validity_days: int):
    """
    Fin du dernier jour de validité, à l'heure de l'académie : un abonnement de
    90 jours payé le 12/12 vaut jusqu'au 12/03 à 23:59:59 (heure de Porto-Novo).
    """
    local_day = academy_localtime(start).date() + timedelta(days=validity_days)
    end = datetime.combine(local_day, time(23, 59, 59), tzinfo=academy_tz())
    return end.astimezone(dt_timezone.utc)


def activate_purchase(payment) -> Optional[AICreditBatch]:
    """
    Paiement réussi : les crédits deviennent utilisables, une seule fois (le
    webhook et la vérification peuvent arriver en même temps).
    Expiration : date du paiement réussi + durée de l'abonnement.
    """
    if not payment.ai_plan_id:
        return None
    with transaction.atomic():
        batch = AICreditBatch.objects.select_for_update().filter(payment_id=payment.pk).first()
        if batch is None:
            # Lot absent (ne devrait pas arriver) : valeurs actuelles de l'abonnement.
            plan = AIPlan.objects.get(pk=payment.ai_plan_id)
            prepare_batch(payment, plan)
            batch = AICreditBatch.objects.select_for_update().get(payment_id=payment.pk)
        if batch.activated_at is not None:
            return batch
        start = payment.completed_at or timezone.now()
        batch.activated_at = start
        batch.expires_at = expiry_for(start, batch.validity_days)
        batch.credits_remaining = batch.credits_granted
        batch.save(update_fields=["activated_at", "expires_at", "credits_remaining"])
    return batch


# --------------------------------------------------------------------------- #
# Débit et remboursement
# --------------------------------------------------------------------------- #
@dataclass
class InsufficientCredits(Exception):
    needed: int
    balance: int

    @property
    def message(self) -> str:
        return insufficient_message(self.needed, self.balance)


def _credits(n: int) -> str:
    return f"{n} crédit" if n in (0, 1) else f"{n} crédits"


def insufficient_message(needed: int, current: int) -> str:
    if current <= 0:
        rest = "il ne vous en reste aucun"
    elif current == 1:
        rest = "il vous en reste 1"
    else:
        rest = f"il vous en reste {current}"
    return f"Il vous faut {_credits(needed)}, {rest}. Achetez un abonnement IA pour continuer."


def debit(user, action: str, *, target_label: str = "") -> AIUsage:
    """
    Débite le coût de ``action`` et ouvre une demande « en cours ».
    Lève InsufficientCredits sans rien débiter si le solde ne suffit pas.
    """
    from apps.accounts.models import User

    needed = cost_of(action)
    refund_stale(user.id)
    with transaction.atomic():
        # Une demande à la fois par personne : deux demandes simultanées ne
        # peuvent pas dépenser deux fois les mêmes crédits.
        User.objects.select_for_update().only("pk").get(pk=user.pk)
        batches = list(_usable_batches(user.id).select_for_update().order_by("expires_at", "id"))
        available = sum(b.credits_remaining for b in batches)
        if available < needed:
            raise InsufficientCredits(needed=needed, balance=available)
        allocations = []
        remaining = needed
        for batch in batches:
            if remaining <= 0:
                break
            take = min(batch.credits_remaining, remaining)
            # Mise à jour conditionnelle : jamais sous zéro, même sans verrou.
            updated = AICreditBatch.objects.filter(
                pk=batch.pk, credits_remaining__gte=take
            ).update(credits_remaining=F("credits_remaining") - take)
            if updated != 1:
                raise InsufficientCredits(needed=needed, balance=balance(user.id))
            allocations.append({"batch": batch.pk, "credits": take})
            remaining -= take
        return AIUsage.objects.create(
            user_id=user.id,
            action=action,
            credits=needed,
            status=AIUsageStatus.PENDING,
            allocations=allocations,
            model="simulation" if simulation_enabled() else model_name(),
            target_label=(target_label or "")[:255],
        )


def refund(usage: AIUsage, error_code: str, *, request_id: str = "") -> AIUsage:
    """Échec : les crédits reviennent sur les mêmes lots (une seule fois)."""
    with transaction.atomic():
        locked = AIUsage.objects.select_for_update().get(pk=usage.pk)
        if locked.status != AIUsageStatus.PENDING:
            return locked
        for part in locked.allocations or []:
            AICreditBatch.objects.filter(pk=part["batch"]).update(
                credits_remaining=F("credits_remaining") + int(part["credits"])
            )
        locked.status = AIUsageStatus.REFUNDED
        locked.error_code = (error_code or "FAILED")[:32]
        locked.request_id = (request_id or "")[:128]
        locked.completed_at = timezone.now()
        locked.save(update_fields=["status", "error_code", "request_id", "completed_at"])
    return locked


# Tarifs en dollars par million de jetons : (entrée, sortie, lecture de cache, écriture de cache).
# Le repli serveur (refus) peut faire répondre Claude Opus 5 ou Opus 4.8.
MODEL_PRICES_USD = {
    "claude-opus-5-5": (Decimal("4"), Decimal("20"), Decimal("0.20"), Decimal("5")),
    "claude-opus-5": (Decimal("5"), Decimal("25"), Decimal("0.50"), Decimal("6.25")),
    "claude-opus-4-8": (Decimal("5"), Decimal("25"), Decimal("0.50"), Decimal("6.25")),
}


def estimate_cost_usd(model: str, usage: dict) -> Decimal:
    prices = MODEL_PRICES_USD.get(model) or MODEL_PRICES_USD["claude-opus-5-5"]
    per_token = [p / Decimal(1_000_000) for p in prices]
    total = (
        per_token[0] * int(usage.get("input_tokens") or 0)
        + per_token[1] * int(usage.get("output_tokens") or 0)
        + per_token[2] * int(usage.get("cache_read_tokens") or 0)
        + per_token[3] * int(usage.get("cache_write_tokens") or 0)
    )
    return total.quantize(Decimal("0.000001"))


def succeed(usage: AIUsage, *, tokens: Optional[dict] = None, model: str = "", request_id: str = "") -> AIUsage:
    tokens = tokens or {}
    with transaction.atomic():
        locked = AIUsage.objects.select_for_update().get(pk=usage.pk)
        if locked.status != AIUsageStatus.PENDING:
            return locked
        locked.status = AIUsageStatus.SUCCEEDED
        locked.input_tokens = int(tokens.get("input_tokens") or 0)
        locked.output_tokens = int(tokens.get("output_tokens") or 0)
        locked.cache_read_tokens = int(tokens.get("cache_read_tokens") or 0)
        locked.cache_write_tokens = int(tokens.get("cache_write_tokens") or 0)
        if model:
            locked.model = model[:64]
        locked.estimated_cost_usd = (
            Decimal(0) if locked.model == "simulation" else estimate_cost_usd(locked.model, tokens)
        )
        locked.request_id = (request_id or "")[:128]
        locked.completed_at = timezone.now()
        locked.save()
    return locked


def refund_stale(user_id: int) -> None:
    """Demandes interrompues (processus arrêté pendant l'appel) : crédits rendus."""
    limit = timezone.now() - STALE_PENDING_AFTER
    for usage in AIUsage.objects.filter(
        user_id=user_id, status=AIUsageStatus.PENDING, created_at__lt=limit
    ).only("pk"):
        refund(usage, "INTERRUPTED")
