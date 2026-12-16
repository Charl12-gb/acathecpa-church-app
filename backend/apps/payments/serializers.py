from __future__ import annotations

import re

from rest_framework import serializers

from . import feexpay
from .models import Payment, PaymentMethod
from .services import failure_message


class PaymentResponseSerializer(serializers.ModelSerializer):
    user_id = serializers.IntegerField(read_only=True)
    course_id = serializers.IntegerField(read_only=True, allow_null=True)
    content_id = serializers.IntegerField(read_only=True, allow_null=True)
    course_title = serializers.CharField(source="course.title", read_only=True, allow_null=True)
    content_title = serializers.CharField(source="content.title", read_only=True, allow_null=True)
    content_type = serializers.CharField(source="content.type", read_only=True, allow_null=True)
    ai_plan_id = serializers.IntegerField(read_only=True, allow_null=True)
    ai_plan_name = serializers.SerializerMethodField()
    failure_message = serializers.SerializerMethodField()

    class Meta:
        model = Payment
        fields = [
            "id",
            "user_id",
            "course_id",
            "course_title",
            "content_id",
            "content_title",
            "content_type",
            "ai_plan_id",
            "ai_plan_name",
            "amount",
            "currency",
            "status",
            "payment_method",
            "provider",
            "channel",
            "payment_url",
            "failure_message",
            "transaction_ref",
            "created_at",
            "completed_at",
        ]
        read_only_fields = fields

    def get_ai_plan_name(self, obj: Payment):
        """Nom de l'abonnement au moment de l'achat (il a pu être renommé depuis)."""
        if not obj.ai_plan_id:
            return None
        batch = getattr(obj, "ai_credit_batch", None)  # absent : RelatedObjectDoesNotExist → None
        if batch is not None:
            return batch.plan_name
        return obj.ai_plan.name if obj.ai_plan else None

    def get_failure_message(self, obj: Payment):
        return failure_message(obj.failure_reason) if obj.status == "failed" else None


class PaymentCreateSerializer(serializers.Serializer):
    course_id = serializers.IntegerField(required=False, allow_null=True)
    content_id = serializers.IntegerField(required=False, allow_null=True)
    # Abonnement de l'assistant IA (crédits).
    ai_plan_id = serializers.IntegerField(required=False, allow_null=True)
    # Ignored: the server always charges the catalogue price.
    amount = serializers.FloatField(min_value=0, required=False)
    currency = serializers.CharField(max_length=10, default="XOF", required=False)
    payment_method = serializers.ChoiceField(
        choices=PaymentMethod.choices, required=False, allow_null=True,
        error_messages={"invalid_choice": "Choisissez un moyen de paiement proposé : Mobile Money ou carte bancaire."},
    )
    # FeexPay: Mobile Money network (mtn, moov, celtiis_bj…) and paying number.
    channel = serializers.CharField(max_length=32, required=False, allow_blank=True, allow_null=True)
    phone_number = serializers.CharField(max_length=32, required=False, allow_blank=True, allow_null=True)

    def validate(self, attrs):
        targets = [attrs.get("course_id"), attrs.get("content_id"), attrs.get("ai_plan_id")]
        if sum(1 for t in targets if t) != 1:
            raise serializers.ValidationError("Choisissez le cours ou le contenu à acheter.")
        return attrs

    def validate_for_feexpay(self) -> dict:
        """
        Extra checks when the payment goes through FeexPay (raises ValidationError,
        keyed by field; the view answers with the sentence alone).
        """
        data = self.validated_data
        method = data.get("payment_method") or PaymentMethod.MOBILE_MONEY
        if method == PaymentMethod.BANK_TRANSFER:
            raise serializers.ValidationError(
                {"payment_method": "Le virement bancaire n'est pas proposé en ligne."}
            )
        channel = (data.get("channel") or "").strip().lower()
        phone = data.get("phone_number") or ""

        if method == PaymentMethod.CARD:
            from django.conf import settings

            if not settings.FEEXPAY_CARD_ENABLED:
                raise serializers.ValidationError(
                    {"payment_method": "Le paiement par carte n'est pas disponible."}
                )
            digits = re.sub(r"\D", "", phone)
            if len(digits) < 8:
                raise serializers.ValidationError(
                    {"phone_number": "Indiquez un numéro de téléphone avec l'indicatif du pays."}
                )
            return {"method": method, "channel": None, "phone_number": digits}

        if channel not in feexpay.enabled_channels():
            raise serializers.ValidationError({"channel": "Choisissez un réseau Mobile Money."})
        normalized = feexpay.normalize_phone(phone, channel)
        dial_code = feexpay.MOBILE_CHANNELS[channel]["dial_code"]
        local_part = normalized[len(dial_code):]
        if not 8 <= len(local_part) <= 10:
            raise serializers.ValidationError(
                {"phone_number": "Numéro Mobile Money invalide pour ce pays."}
            )
        return {"method": method, "channel": channel, "phone_number": normalized}
