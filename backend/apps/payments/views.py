"""
Payment endpoints.

Mounted at `/api/v1/payments/`.

    GET    /config                 What the checkout offers (provider, sandbox,
                                   Mobile Money networks, card).
    POST   /                       Start a payment for a course, a content OR
                                   an AI plan (credits of the AI assistant).
                                   With FeexPay: USSD push on the phone, or a
                                   ``payment_url`` (card, Wave, Orange).
    GET    /{payment_id}           Detail (own payments only). A pending FeexPay
                                   payment is re-checked with FeexPay's API.
    POST   /{payment_id}/confirm   Simulated checkout only (development).
    GET    /me                     Current user's payment history
    POST   /webhook/feexpay        FeexPay notification: triggers a re-check.
                                   Signed (secret or token): refused unsigned
                                   outside the sandbox.

A payment is marked as paid ONLY by the server, after FeexPay's status API has
confirmed the transaction (amount and reference included). The browser can
never confirm a payment itself outside the development simulation.
"""
from __future__ import annotations

import json
import logging

from django.conf import settings
from django.db import transaction
from rest_framework import serializers as drf_serializers
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.ai_assist.models import AIPlan
from apps.permissions.permissions import check_permission
from apps.content.models import Content, ContentStatus
from apps.courses.models import Course, CourseStatus

from . import feexpay, services
from .models import PaymentStatus
from .serializers import PaymentCreateSerializer, PaymentResponseSerializer

logger = logging.getLogger(__name__)

EMAIL_NOT_VERIFIED = (
    "Confirmez d'abord votre adresse email (lien envoyé à l'inscription) "
    "avant d'effectuer un paiement."
)
COURSE_NOT_OPEN = "Cette formation n'est pas ouverte aux inscriptions pour le moment."
CONTENT_NOT_ON_SALE = "Ce contenu n'est pas en vente pour le moment."


def _refusal(errors) -> Response:
    """
    A refused purchase request: one French sentence in ``detail``, never the
    technical field name (« payment_method : … »); the field goes in ``field``.
    """
    field, value = None, errors
    while isinstance(value, (dict, list)) and value:
        if isinstance(value, dict):
            field, value = next(iter(value.items()))
        else:
            value = value[0]
    body = {"detail": str(value) if value else "Demande de paiement invalide."}
    if field and field not in ("non_field_errors", "detail"):
        body["field"] = field
    return Response(body, status=status.HTTP_400_BAD_REQUEST)


def _ai_plan_refusal(user, plan_id: int) -> Response | None:
    """An AI plan is sold only to those who may use the assistant, once it is configured."""
    from apps.ai_assist import credits as ai_credits
    from apps.ai_assist.views import AI_NOT_CONFIGURED, FORBIDDEN, PLAN_NOT_FOUND

    if not check_permission(user, "use_ai_assistant"):
        return Response({"detail": FORBIDDEN, "code": "FORBIDDEN"}, status=status.HTTP_403_FORBIDDEN)
    if not ai_credits.is_configured():
        return Response(
            {"detail": AI_NOT_CONFIGURED, "code": "AI_NOT_CONFIGURED"},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    if not AIPlan.objects.filter(pk=plan_id, is_active=True).exists():
        return Response({"detail": PLAN_NOT_FOUND, "code": "PLAN_NOT_FOUND"}, status=status.HTTP_404_NOT_FOUND)
    return None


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
            # Test numbers of the sandbox, shown in the checkout window.
            "sandbox_notice": feexpay.SANDBOX_NOTICE if settings.FEEXPAY_SANDBOX else None,
        })


class InitiatePaymentView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = PaymentCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return _refusal(serializer.errors)
        data = serializer.validated_data
        currency = data.get("currency", "XOF")

        # A purchase needs a confirmed email address (receipt, account recovery).
        if not request.user.email_verified:
            return Response({"detail": EMAIL_NOT_VERIFIED}, status=status.HTTP_403_FORBIDDEN)

        # --- What is bought: the price always comes from the catalogue -------
        if data.get("ai_plan_id"):
            refusal = _ai_plan_refusal(request.user, data["ai_plan_id"])
            if refusal is not None:
                return refusal
            plan = AIPlan.objects.get(pk=data["ai_plan_id"])
            target = {"ai_plan_id": plan.id}
            amount = plan.price
            description = f"ACATHECPA abonnement IA {plan.id}"
        elif data.get("course_id"):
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
            # A draft course takes no enrolment: it cannot be bought either.
            if course.status != CourseStatus.PUBLISHED:
                return Response({"detail": COURSE_NOT_OPEN}, status=status.HTTP_400_BAD_REQUEST)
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
            if content.status != ContentStatus.PUBLISHED:
                return Response({"detail": CONTENT_NOT_ON_SALE}, status=status.HTTP_400_BAD_REQUEST)
            target = {"content_id": content.id}
            amount = content.price
            description = f"ACATHECPA contenu {content.id}"

        # --- Simulated checkout (development only) ---------------------------
        if services.simulation_enabled():
            with transaction.atomic():
                # One purchase at a time per buyer (double click, two tabs).
                User.objects.select_for_update().only("pk").get(pk=request.user.pk)
                earlier = services.open_payment(request.user.id, **target)
                if earlier:
                    return self._earlier_payment(earlier)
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

        try:
            options = serializer.validate_for_feexpay()
        except drf_serializers.ValidationError as exc:
            return _refusal(exc.detail)

        # --- One purchase, one debit ----------------------------------------
        # An earlier attempt still waiting for the buyer is reused (same means
        # of payment) or blocks a second request to the buyer's phone.
        # FeexPay is asked about the earlier attempts first, outside the lock:
        # under it, only the database is read (a request arriving meanwhile
        # sees the payment created here and reuses it).
        services.refresh_attempts(request.user.id, **target)
        with transaction.atomic():
            User.objects.select_for_update().only("pk").get(pk=request.user.pk)
            earlier = services.open_payment(request.user.id, **target)
            if earlier and (
                earlier.status != PaymentStatus.PENDING
                or services.same_request(
                    earlier,
                    method=options["method"],
                    channel=options["channel"],
                    phone_number=options["phone_number"],
                )
            ):
                return self._earlier_payment(earlier)
            if earlier:
                return Response(
                    {"detail": services.pending_message(earlier), "code": "PAYMENT_PENDING", "payment_id": earlier.id},
                    status=status.HTTP_409_CONFLICT,
                )
            payment = services.create_payment(
                user_id=request.user.id,
                amount=amount,
                currency=currency,
                payment_method=options["method"],
                provider="feexpay",
                channel="card" if options["method"] == "card" else options["channel"],
                phone_number=options["phone_number"],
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
            # FeexPay unreachable or failing: not the buyer's fault (503).
            return Response(
                {"detail": exc.message, "code": exc.code, "payment_id": payment.id},
                status=status.HTTP_503_SERVICE_UNAVAILABLE
                if services.is_service_down(exc.code)
                else status.HTTP_400_BAD_REQUEST,
            )
        return Response(PaymentResponseSerializer(payment).data, status=status.HTTP_201_CREATED)

    @staticmethod
    def _earlier_payment(payment) -> Response:
        """
        The buyer's earlier attempt, already paid or still waiting for him:
        answered instead of a new payment (``reused``), never a second debit.
        """
        data = PaymentResponseSerializer(payment).data
        data["reused"] = True
        return Response(data, status=status.HTTP_200_OK)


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
            if not feexpay.webhook_auth_configured():
                logger.error(
                    "FeexPay webhook refused: set FEEXPAY_WEBHOOK_SECRET or FEEXPAY_WEBHOOK_TOKEN "
                    "(required outside the sandbox)"
                )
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
