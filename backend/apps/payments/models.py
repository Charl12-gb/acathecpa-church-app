"""
Models for the `payments` app.

Mirrors `backend/app/models/payment.py` (FastAPI). Same `payments` table.
"""
from __future__ import annotations

from django.conf import settings
from django.db import models


class PaymentStatus(models.TextChoices):
    PENDING = "pending", "En attente"
    COMPLETED = "completed", "Réussi"
    FAILED = "failed", "Échoué"
    REFUNDED = "refunded", "Remboursé"


class PaymentMethod(models.TextChoices):
    MOBILE_MONEY = "mobile_money", "Mobile Money"
    CARD = "card", "Carte bancaire"
    BANK_TRANSFER = "bank_transfer", "Virement bancaire"


class Payment(models.Model):
    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="payments",
        db_column="user_id",
    )
    course = models.ForeignKey(
        "courses.Course",
        on_delete=models.PROTECT,
        related_name="payments",
        db_column="course_id",
        null=True,
        blank=True,
    )
    # A payment is never erased with its content (see ContentViewSet.destroy).
    content = models.ForeignKey(
        "content.Content",
        on_delete=models.PROTECT,
        related_name="payments",
        db_column="content_id",
        null=True,
        blank=True,
    )
    # Abonnement de l'assistant IA (crédits) : jamais effacé s'il a été acheté.
    ai_plan = models.ForeignKey(
        "ai_assist.AIPlan",
        on_delete=models.PROTECT,
        related_name="payments",
        db_column="ai_plan_id",
        null=True,
        blank=True,
    )
    amount = models.FloatField()
    currency = models.CharField(max_length=10, default="XOF")
    status = models.CharField(
        max_length=16, choices=PaymentStatus.choices, default=PaymentStatus.PENDING
    )
    payment_method = models.CharField(
        max_length=32, choices=PaymentMethod.choices, blank=True, null=True
    )
    transaction_ref = models.CharField(
        max_length=255, unique=True, blank=True, null=True, db_index=True
    )
    # Payment provider ("feexpay", "simulation") and its own reference.
    provider = models.CharField(max_length=20, default="simulation")
    provider_reference = models.CharField(
        max_length=128, unique=True, blank=True, null=True
    )
    # FeexPay channel (mtn, moov, celtiis_bj, card…) and the paying number.
    channel = models.CharField(max_length=32, blank=True, null=True)
    phone_number = models.CharField(max_length=32, blank=True, null=True)
    # Card / Wave / Orange: page where the customer completes the payment.
    payment_url = models.CharField(max_length=1024, blank=True, null=True)
    # Provider code explaining a failure (e.g. LOW_BALANCE…, PAYER_NOT_FOUND).
    failure_reason = models.CharField(max_length=128, blank=True, null=True)
    last_checked_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        db_table = "payments"
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(course__isnull=False, content__isnull=True, ai_plan__isnull=True)
                    | models.Q(course__isnull=True, content__isnull=False, ai_plan__isnull=True)
                    | models.Q(course__isnull=True, content__isnull=True, ai_plan__isnull=False)
                ),
                name="payment_target_exactly_one",
            )
        ]

    def __str__(self) -> str:  # pragma: no cover
        if self.course_id:
            target = f"course={self.course_id}"
        elif self.content_id:
            target = f"content={self.content_id}"
        else:
            target = f"ai_plan={self.ai_plan_id}"
        return f"Payment(id={self.id}, user={self.user_id}, {target}, status={self.status})"
