"""
Payment endpoints.

Mounted at `/api/v1/payments/`.

    GET    /config                 What the checkout offers (provider, sandbox,
                                   Mobile Money networks, card).
    POST   /                       Start a payment for a course OR content.
                                   With FeexPay: USSD push on the phone, or a
                                   ``payment_url`` (card, Wave, Orange).
    GET    /{payment_id}           Detail (own payments only). A pending FeexPay
                                   payment is re-checked with FeexPay's API.
    POST   /{payment_id}/confirm   Simulated checkout only (development).
    GET    /me                     Current user's payment history
    POST   /webhook/feexpay        FeexPay notification: triggers a re-check.

A payment is marked as paid ONLY by the server, after FeexPay's status API has
confirmed the transaction (amount and reference included). The browser can
never confirm a payment itself outside the development simulation.
"""
from __future__ import annotations

import json
import logging

from django.conf import settings
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.content.models import Content
from apps.courses.models import Course

from . import feexpay, services
from .models import PaymentStatus
from .serializers import PaymentCreateSerializer, PaymentResponseSerializer

logger = logging.getLogger(__name__)

EMAIL_NOT_VERIFIED = (
    "Confirmez d'abord votre adresse email (lien envoyé à l'inscription) "
    "avant d'effectuer un paiement."
)


class PaymentConfigView(APIView):
    """Public: lets the checkout window show the right options and notices."""

    authentication_classes: list = []
    permission_classes = [AllowAny]

    def get(self, request):
        if services.simulation_enabled():
            return Response({
                "provider": "simulation",
                "mode": "simulation",
                "available": True,
                "mobile_money": [],
                "card": False,
            })
        channels = [
            {"id": code, **{k: v for k, v in feexpay.MOBILE_CHANNELS[code].items()}}
            for code in feexpay.enabled_channels()
        ]
        return Response({
            "provider": "feexpay",
            "mode": "sandbox" if settings.FEEXPAY_SANDBOX else "live",
            "available": feexpay.is_configured(),
            "mobile_money": channels,
            "card": bool(settings.FEEXPAY_CARD_ENABLED),
        })


class InitiatePaymentView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = PaymentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        currency = data.get("currency", "XOF")

        # A purchase needs a confirmed email address (receipt, account recovery).
        if not request.user.email_verified:
            return Response({"detail": EMAIL_NOT_VERIFIED}, status=status.HTTP_403_FORBIDDEN)

        # --- What is bought: the price always comes from the catalogue -------
        if data.get("course_id"):
            course = Course.objects.filter(pk=data["course_id"]).first()
            if not course:
                return Response({"detail": "Cours introuvable."}, status=status.HTTP_404_NOT_FOUND)
            if course.is_free or not course.price or course.price <= 0:
                return Response(
                    {"detail": "Ce cours est gratuit, aucun paiement nécessaire."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if services.has_completed_payment(request.user.id, course.id):
                return Response(
                    {"detail": "Vous avez déjà payé pour ce cours."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            target = {"course_id": course.id}
            amount = course.price
            description = f"ACATHECPA cours {course.id}"
        else:
            content = Content.objects.filter(pk=data["content_id"]).first()
            if not content:
                return Response({"detail": "Contenu introuvable."}, status=status.HTTP_404_NOT_FOUND)
            if not content.is_premium or not content.price or content.price <= 0:
                return Response(
                    {"detail": "Ce contenu est gratuit, aucun paiement nécessaire."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if services.has_completed_content_payment(request.user.id, content.id):
                return Response(
                    {"detail": "Vous avez déjà payé pour ce contenu."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            target = {"content_id": content.id}
            amount = content.price
            description = f"ACATHECPA contenu {content.id}"

        # --- Simulated checkout (development only) ---------------------------
        if services.simulation_enabled():
            payment = services.create_payment(
                user_id=request.user.id,
                amount=amount,
                currency=currency,
                payment_method=data.get("payment_method"),
                **target,
            )
            return Response(PaymentResponseSerializer(payment).data, status=status.HTTP_201_CREATED)

        if settings.PAYMENT_PROVIDER != "feexpay" or not feexpay.is_configured():
            return Response(
                {"detail": "Le paiement en ligne n'est pas encore disponible. Réessayez plus tard ou contactez-nous."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        options = serializer.validate_for_feexpay()
        payment = services.create_payment(
            user_id=request.user.id,
            amount=amount,
            currency=currency,
            payment_method=options["method"],
            **target,
        )
        try:
            payment = services.start_feexpay_payment(
                payment,
                user=request.user,
                method=options["method"],
                channel=options["channel"],
                phone_number=options["phone_number"],
                description=description,
            )
        except services.PaymentProviderError as exc:
            return Response(
                {"detail": exc.message, "code": exc.code, "payment_id": payment.id},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(PaymentResponseSerializer(payment).data, status=status.HTTP_201_CREATED)


class ConfirmPaymentView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, payment_id: int):
        # Self-confirmation only exists in the development simulation; with a
        # real provider the server confirms payments after checking them.
        if not services.simulation_enabled():
            return Response(
                {"detail": "La confirmation manuelle des paiements est désactivée."},
                status=status.HTTP_403_FORBIDDEN,
            )
        outcome = request.data.get("simulate", "success")
        if outcome == "failure":
            payment = services.fail_payment(payment_id, request.user.id)
        else:
            payment = services.confirm_payment(payment_id, request.user.id)
        if not payment:
            return Response({"detail": "Paiement introuvable."}, status=status.HTTP_404_NOT_FOUND)
        return Response(PaymentResponseSerializer(payment).data)


class MyPaymentsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            skip = max(int(request.query_params.get("skip", 0)), 0)
            limit = min(max(int(request.query_params.get("limit", 50)), 1), 200)
        except ValueError:
            skip, limit = 0, 50
        payments = services.get_user_payments(request.user.id, skip, limit)
        return Response(PaymentResponseSerializer(payments, many=True).data)


class PaymentDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, payment_id: int):
        payment = services.get_payment_by_id(payment_id)
        if not payment or payment.user_id != request.user.id:
            return Response({"detail": "Paiement introuvable."}, status=status.HTTP_404_NOT_FOUND)
        if payment.status == PaymentStatus.PENDING:
            payment = services.sync_payment(payment)
            payment = services.get_payment_by_id(payment.id)
        return Response(PaymentResponseSerializer(payment).data)


class FeexPayWebhookView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]

    def post(self, request):
        raw_body = request.body
        if not feexpay.verify_webhook(raw_body, request.headers):
            return Response({"detail": "Signature invalide."}, status=status.HTTP_401_UNAUTHORIZED)
        try:
            payload = json.loads(raw_body or b"{}")
        except ValueError:
            return Response({"detail": "Corps illisible."}, status=status.HTTP_400_BAD_REQUEST)
        if isinstance(payload, dict):
            try:
                services.handle_feexpay_webhook(payload)
            except Exception:  # never make FeexPay retry because of our own bug
                logger.exception("FeexPay webhook handling failed")
        return Response({"received": True})
