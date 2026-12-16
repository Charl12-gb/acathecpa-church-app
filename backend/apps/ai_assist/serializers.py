from __future__ import annotations

from rest_framework import serializers

from .models import AIPlan, AIUsage


def _bounded_int(label_message: str, minimum: int, maximum: int, **extra) -> serializers.IntegerField:
    return serializers.IntegerField(
        min_value=minimum,
        max_value=maximum,
        error_messages={
            "min_value": label_message,
            "max_value": label_message,
            "invalid": label_message,
            "required": label_message,
            "null": label_message,
            "max_string_length": label_message,
        },
        **extra,
    )


class AIPlanPublicSerializer(serializers.ModelSerializer):
    class Meta:
        model = AIPlan
        fields = ("id", "name", "description", "price", "credits", "validity_days")
        read_only_fields = fields


class AIPlanAdminSerializer(serializers.ModelSerializer):
    name = serializers.CharField(
        max_length=100,
        error_messages={
            "required": "Indiquez le nom de l'abonnement.",
            "blank": "Indiquez le nom de l'abonnement.",
            "null": "Indiquez le nom de l'abonnement.",
            "max_length": "Le nom ne doit pas dépasser 100 caractères.",
        },
    )
    description = serializers.CharField(
        max_length=500,
        required=False,
        allow_blank=True,
        error_messages={"max_length": "La description ne doit pas dépasser 500 caractères."},
    )
    price = _bounded_int("Le prix doit être un nombre entier entre 100 et 10 000 000 FCFA.", 100, 10_000_000)
    credits = _bounded_int("Le nombre de crédits doit être compris entre 1 et 100 000.", 1, 100_000)
    validity_days = _bounded_int("La durée doit être comprise entre 1 et 730 jours.", 1, 730)
    is_active = serializers.BooleanField(required=False)
    sort_order = serializers.IntegerField(
        required=False,
        min_value=-10_000,
        max_value=10_000,
        error_messages={
            "invalid": "L'ordre d'affichage doit être un nombre entier.",
            "min_value": "L'ordre d'affichage doit être compris entre -10 000 et 10 000.",
            "max_value": "L'ordre d'affichage doit être compris entre -10 000 et 10 000.",
        },
    )
    purchases_count = serializers.SerializerMethodField()

    class Meta:
        model = AIPlan
        fields = (
            "id", "name", "description", "price", "credits", "validity_days",
            "is_active", "sort_order", "purchases_count", "created_at", "updated_at",
        )
        read_only_fields = ("id", "purchases_count", "created_at", "updated_at")

    def validate_name(self, value: str) -> str:
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Indiquez le nom de l'abonnement.")
        return value

    def validate_description(self, value: str) -> str:
        return (value or "").strip()

    def get_purchases_count(self, obj: AIPlan) -> int:
        count = getattr(obj, "purchases_count", None)
        if count is None:
            from apps.payments.models import PaymentStatus

            count = obj.payments.filter(status=PaymentStatus.COMPLETED).count()
        return count


class AIUsageSerializer(serializers.ModelSerializer):
    action_label = serializers.CharField(source="get_action_display", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = AIUsage
        fields = (
            "id", "action", "action_label", "credits", "status", "status_label",
            "created_at", "target_label",
        )
        read_only_fields = fields
