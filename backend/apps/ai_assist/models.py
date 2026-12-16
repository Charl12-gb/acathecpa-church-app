"""
Assistant IA (Claude) : abonnements, coûts des actions, crédits achetés et
journal d'utilisation.

Rien n'est gratuit : chaque action coûte au moins 1 crédit, et les crédits
viennent uniquement d'abonnements payés (un lot de crédits par achat).
"""
from __future__ import annotations

from django.conf import settings
from django.db import models


class AIAction(models.TextChoices):
    COURSE_PLAN = "course_plan", "Plan d'un cours"
    COURSE_LESSON = "course_lesson", "Rédaction d'une leçon"
    COURSE_QUIZ = "course_quiz", "Questions de quiz"
    SECTION_EDIT = "section_edit", "Modification d'une section"
    ARTICLE = "article", "Rédaction d'un article"
    FIELD_EDIT = "field_edit", "Modification d'un champ"
    COVER_PHOTO = "cover_photo", "Photo libre importée"


# Coûts par défaut (contrat) : utilisés tant que l'administration ne les a pas changés.
DEFAULT_COSTS = {
    AIAction.COURSE_PLAN: 3,
    AIAction.COURSE_LESSON: 2,
    AIAction.COURSE_QUIZ: 2,
    AIAction.SECTION_EDIT: 2,
    AIAction.ARTICLE: 3,
    AIAction.FIELD_EDIT: 1,
    AIAction.COVER_PHOTO: 1,
}


class AIPlan(models.Model):
    """Abonnement IA proposé à la vente (configuré par l'administration)."""

    name = models.CharField(max_length=100)
    description = models.CharField(max_length=500, blank=True, default="")
    price = models.PositiveIntegerField(help_text="Prix en FCFA")
    credits = models.PositiveIntegerField()
    validity_days = models.PositiveIntegerField()
    is_active = models.BooleanField(default=True)
    sort_order = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "ai_plans"
        ordering = ["sort_order", "price", "id"]
        constraints = [
            models.CheckConstraint(condition=models.Q(price__gte=100), name="ai_plan_price_min"),
            models.CheckConstraint(condition=models.Q(credits__gte=1), name="ai_plan_credits_min"),
            models.CheckConstraint(condition=models.Q(validity_days__gte=1), name="ai_plan_validity_min"),
        ]

    def __str__(self) -> str:  # pragma: no cover
        return self.name


class AIActionCost(models.Model):
    """Coût en crédits d'une action (au moins 1 : rien n'est gratuit)."""

    action = models.CharField(max_length=32, choices=AIAction.choices, unique=True)
    credits = models.PositiveIntegerField()
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "ai_action_costs"
        ordering = ["action"]
        constraints = [
            models.CheckConstraint(condition=models.Q(credits__gte=1), name="ai_action_cost_min_one"),
        ]

    def __str__(self) -> str:  # pragma: no cover
        return f"{self.action}={self.credits}"


class AICreditBatch(models.Model):
    """
    Crédits d'un achat d'abonnement. Créé avec le paiement (valeurs figées au
    moment de l'achat), activé une seule fois quand le paiement réussit.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ai_credit_batches"
    )
    plan = models.ForeignKey(AIPlan, on_delete=models.PROTECT, related_name="batches")
    # Un paiement réussi n'est jamais effacé ; un paiement échoué ou en attente
    # peut l'être (suppression d'un compte avec ses données) : son lot part avec lui.
    payment = models.OneToOneField(
        "payments.Payment", on_delete=models.CASCADE, related_name="ai_credit_batch"
    )
    # Figés au moment de l'achat.
    plan_name = models.CharField(max_length=100)
    price = models.PositiveIntegerField()
    validity_days = models.PositiveIntegerField()
    credits_granted = models.PositiveIntegerField()
    # 0 tant que le paiement n'a pas réussi.
    credits_remaining = models.PositiveIntegerField(default=0)
    activated_at = models.DateTimeField(blank=True, null=True)
    expires_at = models.DateTimeField(blank=True, null=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "ai_credit_batches"
        ordering = ["expires_at", "id"]
        indexes = [models.Index(fields=["user", "expires_at"], name="ai_batch_user_expiry")]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(credits_remaining__gte=0)
                & models.Q(credits_remaining__lte=models.F("credits_granted")),
                name="ai_batch_remaining_bounds",
            ),
        ]

    def __str__(self) -> str:  # pragma: no cover
        return f"AICreditBatch(user={self.user_id}, {self.credits_remaining}/{self.credits_granted})"


class AIUsageStatus(models.TextChoices):
    PENDING = "pending", "En cours"
    SUCCEEDED = "succeeded", "Réussie"
    REFUNDED = "refunded", "Échouée, crédits rendus"


class AIUsage(models.Model):
    """Une demande à l'assistant (ou un import de photo) et ses crédits."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ai_usages"
    )
    action = models.CharField(max_length=32, choices=AIAction.choices)
    credits = models.PositiveIntegerField()
    status = models.CharField(
        max_length=16, choices=AIUsageStatus.choices, default=AIUsageStatus.PENDING, db_index=True
    )
    # Répartition du débit sur les lots : [{"batch": id, "credits": n}, …]
    allocations = models.JSONField(default=list, blank=True)
    model = models.CharField(max_length=64, blank=True, default="")
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    cache_read_tokens = models.PositiveIntegerField(default=0)
    cache_write_tokens = models.PositiveIntegerField(default=0)
    estimated_cost_usd = models.DecimalField(max_digits=12, decimal_places=6, default=0)
    error_code = models.CharField(max_length=32, blank=True, default="")
    request_id = models.CharField(max_length=128, blank=True, default="")
    target_label = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    completed_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        db_table = "ai_usages"
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["user", "created_at"], name="ai_usage_user_date")]
        constraints = [
            models.CheckConstraint(condition=models.Q(credits__gte=1), name="ai_usage_credits_min_one"),
        ]

    def __str__(self) -> str:  # pragma: no cover
        return f"AIUsage(user={self.user_id}, {self.action}, {self.status})"
