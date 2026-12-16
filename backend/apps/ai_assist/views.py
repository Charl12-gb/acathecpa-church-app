"""
Assistant IA (Claude). Monté sous /api/v1/ai/.

Côté utilisateur (droit use_ai_assistant) :
    GET  /account               solde, lots de crédits, coûts des actions
    GET  /plans                 abonnements en vente
    GET  /usage?page=1          historique des demandes (20 par page)
    POST /generate              une rédaction par Claude (crédits débités avant,
                                rendus en cas d'échec)
    GET  /photos/search         photos libres (Pexels)
    POST /photos/import         importe une photo des derniers résultats

Côté administration (droit manage_ai_settings) :
    GET/POST          /admin/plans
    PATCH/DELETE      /admin/plans/{id}
    GET/PUT           /admin/costs
    GET               /admin/stats?from=AAAA-MM-JJ&to=AAAA-MM-JJ

Rien n'est enregistré dans un cours ou un article ici : la personne voit la
proposition, l'accepte ou l'ignore, puis enregistre comme d'habitude.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, time, timedelta

from django.db import models, transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts import throttle
from apps.audit.models import AuditAction
from apps.audit.services import record
from apps.payments.models import Payment, PaymentStatus
from apps.permissions.permissions import check_permission
from config.academy_time import academy_today, academy_tz

from . import credits as ai_credits
from .models import AIAction, AIActionCost, AICreditBatch, AIPlan, AIUsage, AIUsageStatus
from .serializers import AIPlanAdminSerializer, AIPlanPublicSerializer, AIUsageSerializer

logger = logging.getLogger(__name__)

FORBIDDEN = "Vous n'avez pas le droit d'utiliser l'assistant IA."
FORBIDDEN_ADMIN = "Vous n'avez pas le droit de gérer l'assistant IA."
AI_NOT_CONFIGURED = "L'assistant IA n'est pas encore disponible. Réessayez plus tard."
PLAN_NOT_FOUND = "Cet abonnement IA n'existe pas ou n'est plus proposé."
PLAN_PURCHASED = "Cet abonnement a déjà été acheté : désactivez-le plutôt."

# Limites par personne et par heure.
GENERATE_MAX_PER_HOUR = 60
PHOTO_SEARCH_MAX_PER_HOUR = 30
PHOTO_IMPORT_MAX_PER_HOUR = 30
HOUR = 60 * 60

USAGE_PAGE_SIZE = 20


def error(message: str, code: str, http_status: int, **extra) -> Response:
    return Response({"detail": message, "code": code, **extra}, status=http_status)


def wait_label(seconds: int) -> str:
    minutes = max(1, (seconds + 59) // 60)
    return "1 minute" if minutes == 1 else f"{minutes} minutes"


def too_many(seconds: int) -> Response:
    response = error(
        f"Vous avez fait beaucoup de demandes en peu de temps. Réessayez dans {wait_label(seconds)}.",
        "TOO_MANY_REQUESTS",
        status.HTTP_429_TOO_MANY_REQUESTS,
        retry_after=seconds,
    )
    response["Retry-After"] = str(seconds)
    return response


def quota_exceeded(user, kind: str, limit: int) -> Response | None:
    """429 si la limite horaire est atteinte (sans compter cette demande)."""
    wait = throttle.quota_retry_after(f"ai-{kind}:{user.pk}", limit, HOUR)
    return too_many(wait) if wait else None


def count_use(user, kind: str) -> None:
    throttle.quota_hit(f"ai-{kind}:{user.pk}", HOUR)


def insufficient(exc: ai_credits.InsufficientCredits) -> Response:
    return error(
        exc.message, "INSUFFICIENT_CREDITS", status.HTTP_402_PAYMENT_REQUIRED,
        needed=exc.needed, balance=exc.balance,
    )


def not_configured() -> Response:
    return error(AI_NOT_CONFIGURED, "AI_NOT_CONFIGURED", status.HTTP_503_SERVICE_UNAVAILABLE)


class CanUseAssistant(BasePermission):
    message = {"detail": FORBIDDEN, "code": "FORBIDDEN"}

    def has_permission(self, request, view) -> bool:
        return check_permission(request.user, "use_ai_assistant")


class CanManageAssistant(BasePermission):
    message = {"detail": FORBIDDEN_ADMIN, "code": "FORBIDDEN"}

    def has_permission(self, request, view) -> bool:
        return check_permission(request.user, "manage_ai_settings")


class AssistantView(APIView):
    permission_classes = [IsAuthenticated, CanUseAssistant]


class AdminView(APIView):
    permission_classes = [IsAuthenticated, CanManageAssistant]


# --------------------------------------------------------------------------- #
# Côté utilisateur
# --------------------------------------------------------------------------- #
class AccountView(AssistantView):
    def get(self, request):
        return Response(ai_credits.account(request.user))


class PlansView(AssistantView):
    def get(self, request):
        plans = AIPlan.objects.filter(is_active=True).order_by("sort_order", "price", "id")
        return Response(AIPlanPublicSerializer(plans, many=True).data)


class UsageView(AssistantView):
    def get(self, request):
        try:
            page = max(1, int(request.query_params.get("page", 1)))
        except (TypeError, ValueError):
            page = 1
        qs = AIUsage.objects.filter(user=request.user).exclude(status=AIUsageStatus.PENDING)
        start = (page - 1) * USAGE_PAGE_SIZE
        return Response({
            "count": qs.count(),
            "results": AIUsageSerializer(qs[start:start + USAGE_PAGE_SIZE], many=True).data,
        })


# --------------------------------------------------------------------------- #
# Administration
# --------------------------------------------------------------------------- #
PLAN_FIELD_LABELS = {
    "name": "Nom", "description": "Description", "price": "Prix", "credits": "Crédits",
    "validity_days": "Durée", "is_active": "Proposé à l'achat", "sort_order": "Ordre d'affichage",
}


def _plans_with_counts():
    return AIPlan.objects.annotate(
        purchases_count=models.Count(
            "payments", filter=models.Q(payments__status=PaymentStatus.COMPLETED)
        )
    ).order_by("sort_order", "price", "id")


class AdminPlansView(AdminView):
    def get(self, request):
        return Response(AIPlanAdminSerializer(_plans_with_counts(), many=True).data)

    def post(self, request):
        serializer = AIPlanAdminSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        plan = serializer.save()
        record(request.user, AuditAction.AI_PLAN_CREATED, target_type="ai_plan",
               target_id=plan.id, target_label=plan.name,
               price=plan.price, credits=plan.credits, validity_days=plan.validity_days)
        return Response(AIPlanAdminSerializer(plan).data, status=status.HTTP_201_CREATED)


class AdminPlanDetailView(AdminView):
    def _get(self, plan_id: int):
        return _plans_with_counts().filter(pk=plan_id).first()

    def get(self, request, plan_id: int):
        plan = self._get(plan_id)
        if plan is None:
            return error(PLAN_NOT_FOUND, "PLAN_NOT_FOUND", status.HTTP_404_NOT_FOUND)
        return Response(AIPlanAdminSerializer(plan).data)

    def patch(self, request, plan_id: int):
        plan = self._get(plan_id)
        if plan is None:
            return error(PLAN_NOT_FOUND, "PLAN_NOT_FOUND", status.HTTP_404_NOT_FOUND)
        before = {field: getattr(plan, field) for field in PLAN_FIELD_LABELS}
        serializer = AIPlanAdminSerializer(plan, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        plan = serializer.save()
        changed = [label for field, label in PLAN_FIELD_LABELS.items() if getattr(plan, field) != before[field]]
        if changed:
            record(request.user, AuditAction.AI_PLAN_UPDATED, target_type="ai_plan",
                   target_id=plan.id, target_label=plan.name, fields=changed)
        return Response(AIPlanAdminSerializer(self._get(plan.id)).data)

    put = patch

    def delete(self, request, plan_id: int):
        with transaction.atomic():
            plan = AIPlan.objects.select_for_update().filter(pk=plan_id).first()
            if plan is None:
                return error(PLAN_NOT_FOUND, "PLAN_NOT_FOUND", status.HTTP_404_NOT_FOUND)
            # Un paiement (même en attente ou échoué) garde son abonnement.
            if Payment.objects.filter(ai_plan_id=plan.id).exists():
                return error(PLAN_PURCHASED, "PLAN_PURCHASED", status.HTTP_409_CONFLICT)
            record(request.user, AuditAction.AI_PLAN_DELETED, target_type="ai_plan",
                   target_id=plan.id, target_label=plan.name)
            plan.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


COST_MESSAGE = "Chaque coût doit être un nombre entier de crédits entre 1 et 1 000."


class AdminCostsView(AdminView):
    def get(self, request):
        return Response(ai_credits.actions_list())

    def put(self, request):
        values = request.data.get("costs") if isinstance(request.data, dict) else None
        if not isinstance(values, dict) or not values:
            return error("Indiquez les coûts à enregistrer.", "INVALID", status.HTTP_400_BAD_REQUEST)
        errors = {}
        cleaned = {}
        known = {choice.value for choice in AIAction}
        for action, raw in values.items():
            if action not in known:
                errors[f"costs.{action}"] = ["Action inconnue."]
                continue
            if isinstance(raw, bool) or not isinstance(raw, (int, str)):
                errors[f"costs.{action}"] = [COST_MESSAGE]
                continue
            try:
                credits = int(str(raw).strip())
            except ValueError:
                errors[f"costs.{action}"] = [COST_MESSAGE]
                continue
            if not 1 <= credits <= 1000:
                errors[f"costs.{action}"] = [COST_MESSAGE]
                continue
            cleaned[action] = credits
        if errors:
            return Response(errors, status=status.HTTP_400_BAD_REQUEST)

        before = ai_credits.costs()
        with transaction.atomic():
            for action, credits in cleaned.items():
                AIActionCost.objects.update_or_create(action=action, defaults={"credits": credits})
        changes = {
            # Clé = libellé français de l'action, affiché tel quel par le journal.
            ai_credits.action_label(action): {"old": before[action], "new": credits}
            for action, credits in cleaned.items()
            if before[action] != credits
        }
        if changes:
            record(request.user, AuditAction.AI_COSTS_UPDATED, target_type="ai_costs",
                   target_label="Coûts de l'assistant IA", changes=changes)
        return Response(ai_credits.actions_list())


def _parse_day(raw: str | None) -> date | None:
    if not raw:
        return None
    try:
        return date.fromisoformat(raw.strip())
    except ValueError:
        return None


class AdminStatsView(AdminView):
    def get(self, request):
        raw_from, raw_to = request.query_params.get("from"), request.query_params.get("to")
        today = academy_today()
        day_to = _parse_day(raw_to) if raw_to else today
        day_from = _parse_day(raw_from) if raw_from else (day_to - timedelta(days=29) if day_to else None)
        if day_from is None or day_to is None:
            return error("Dates invalides : utilisez le format AAAA-MM-JJ.", "INVALID_DATES",
                         status.HTTP_400_BAD_REQUEST)
        if day_from > day_to:
            return error("La date de début doit précéder la date de fin.", "INVALID_DATES",
                         status.HTTP_400_BAD_REQUEST)
        tz = academy_tz()
        start = datetime.combine(day_from, time.min, tzinfo=tz)
        end = datetime.combine(day_to + timedelta(days=1), time.min, tzinfo=tz)
        return Response(stats(start, end))


def stats(start, end) -> dict:
    now = timezone.now()
    sold = Payment.objects.filter(
        ai_plan__isnull=False, status=PaymentStatus.COMPLETED,
        completed_at__gte=start, completed_at__lt=end,
    )
    batches_sold = AICreditBatch.objects.filter(payment__in=sold)
    usages = AIUsage.objects.filter(created_at__gte=start, created_at__lt=end)
    succeeded = usages.filter(status=AIUsageStatus.SUCCEEDED)
    expired = AICreditBatch.objects.filter(
        activated_at__isnull=False, expires_at__gte=start, expires_at__lt=min(end, now),
    )
    requests = {choice.value: 0 for choice in AIAction}
    for row in succeeded.values("action").annotate(n=models.Count("id")):
        requests[row["action"]] = row["n"]

    # Les 50 plus gros utilisateurs de la période (crédits utilisés, puis achetés).
    used_by_user = {
        row["user_id"]: row["total"]
        for row in succeeded.values("user_id").annotate(total=models.Sum("credits"))
    }
    bought_by_user = {
        row["user_id"]: row["total"]
        for row in batches_sold.values("user_id").annotate(total=models.Sum("credits_granted"))
    }
    user_ids = sorted(
        set(used_by_user) | set(bought_by_user),
        key=lambda uid: (-(used_by_user.get(uid) or 0), -(bought_by_user.get(uid) or 0), uid),
    )[:50]
    from apps.accounts.models import User

    people = {u.id: u for u in User.objects.filter(pk__in=user_ids).only("id", "name", "email")}
    balances = {
        row["user_id"]: row["total"]
        for row in AICreditBatch.objects.filter(
            user_id__in=user_ids, activated_at__isnull=False, expires_at__gt=now,
        ).values("user_id").annotate(total=models.Sum("credits_remaining"))
    }
    return {
        "from": start.date().isoformat(),
        "to": (end - timedelta(days=1)).date().isoformat(),
        "revenue": int(round(sold.aggregate(total=models.Sum("amount"))["total"] or 0)),
        "plans_sold": sold.count(),
        "credits_sold": batches_sold.aggregate(total=models.Sum("credits_granted"))["total"] or 0,
        "credits_used": succeeded.aggregate(total=models.Sum("credits"))["total"] or 0,
        "credits_expired": expired.aggregate(total=models.Sum("credits_remaining"))["total"] or 0,
        "requests": requests,
        "failed_requests": usages.filter(status=AIUsageStatus.REFUNDED).count(),
        "estimated_cost_usd": float(succeeded.aggregate(total=models.Sum("estimated_cost_usd"))["total"] or 0),
        "users": [
            {
                "user_id": uid,
                "name": getattr(people.get(uid), "name", "") or "",
                "email": getattr(people.get(uid), "email", "") or "",
                "credits_bought": bought_by_user.get(uid) or 0,
                "credits_used": used_by_user.get(uid) or 0,
                "balance": balances.get(uid) or 0,
            }
            for uid in user_ids
        ],
    }


# --------------------------------------------------------------------------- #
# Rédaction
# --------------------------------------------------------------------------- #
def ai_failure(exc) -> Response:
    """Échec de Claude (crédits déjà rendus) : message français et code de l'API."""
    return error(exc.message, exc.code, exc.http_status)


class GenerateView(AssistantView):
    def post(self, request):
        from . import claude, generation

        payload = request.data if isinstance(request.data, dict) else {}
        action = payload.get("action")
        if action not in generation.GENERATION_ACTIONS:
            return error("Action inconnue.", "INVALID_ACTION", status.HTTP_400_BAD_REQUEST)
        if not ai_credits.is_configured():
            return not_configured()
        limited = quota_exceeded(request.user, "generate", GENERATE_MAX_PER_HOUR)
        if limited:
            return limited
        try:
            data = generation.read_input(action, payload.get("input"))
        except generation.InputErrors as exc:
            return Response(exc.errors, status=status.HTTP_400_BAD_REQUEST)

        # Crédits débités AVANT l'appel (rendus en cas d'échec).
        try:
            usage = ai_credits.debit(request.user, action, target_label=generation.target_label(action, data))
        except ai_credits.InsufficientCredits as exc:
            return insufficient(exc)
        count_use(request.user, "generate")

        try:
            completion = generation.run(action, data, simulate=ai_credits.simulation_enabled())
        except claude.AIError as exc:
            ai_credits.refund(usage, exc.code, request_id=exc.request_id)
            return ai_failure(exc)
        except Exception:  # jamais de crédits perdus sur une erreur imprévue
            logger.exception("Rédaction %s : erreur inattendue (demande %s)", action, usage.pk)
            ai_credits.refund(usage, "AI_FAILED")
            return ai_failure(claude.AIFailed())

        ai_credits.succeed(usage, tokens=completion.tokens, model=completion.model,
                           request_id=completion.request_id)
        return Response({
            "action": action,
            "result": completion.data,
            "credits_spent": usage.credits,
            "balance": ai_credits.balance(request.user.id),
        })


# --------------------------------------------------------------------------- #
# Photos libres (Pexels)
# --------------------------------------------------------------------------- #
PHOTOS_NOT_CONFIGURED = "La recherche de photos n'est pas encore disponible."
PHOTOS_UNAVAILABLE = "La recherche de photos ne répond pas pour le moment. Réessayez dans quelques minutes."
PHOTO_UNKNOWN = "Cette photo ne fait plus partie de vos derniers résultats : relancez la recherche."
PHOTO_FAILED = (
    "La photo n'a pas pu être importée. Aucun crédit n'a été débité. "
    "Réessayez ou choisissez une autre photo."
)


def photo_error(code: str) -> Response:
    if code == "PHOTOS_NOT_CONFIGURED":
        return error(PHOTOS_NOT_CONFIGURED, code, status.HTTP_503_SERVICE_UNAVAILABLE)
    if code == "PHOTOS_UNAVAILABLE":
        return error(PHOTOS_UNAVAILABLE, code, status.HTTP_503_SERVICE_UNAVAILABLE)
    return error(PHOTO_FAILED, "PHOTO_FAILED", status.HTTP_502_BAD_GATEWAY)


class PhotoSearchView(AssistantView):
    def get(self, request):
        from . import photos

        if not ai_credits.photos_configured():
            return photo_error("PHOTOS_NOT_CONFIGURED")
        query = (request.query_params.get("q") or "").strip()
        if not query:
            return error("Indiquez ce que vous cherchez (par exemple « bible ouverte »).", "INVALID",
                         status.HTTP_400_BAD_REQUEST)
        if len(query) > 100:
            return error("La recherche ne doit pas dépasser 100 caractères.", "INVALID",
                         status.HTTP_400_BAD_REQUEST)
        try:
            page = min(max(1, int(request.query_params.get("page", 1))), 100)
        except (TypeError, ValueError):
            page = 1
        # Il faut pouvoir payer une photo pour chercher (la recherche ne débite rien).
        cost = ai_credits.cost_of(AIAction.COVER_PHOTO)
        current = ai_credits.balance(request.user.id)
        if current < cost:
            return insufficient(ai_credits.InsufficientCredits(needed=cost, balance=current))
        limited = quota_exceeded(request.user, "photo-search", PHOTO_SEARCH_MAX_PER_HOUR)
        if limited:
            return limited
        count_use(request.user, "photo-search")
        try:
            result = photos.search(request.user.id, query, page, request)
        except photos.PhotoError as exc:
            return photo_error(exc.code)
        return Response({**result, "cost": cost})


class PhotoImportView(AssistantView):
    def post(self, request):
        from apps.uploads.views import save_upload

        from . import photos

        if not ai_credits.photos_configured():
            return photo_error("PHOTOS_NOT_CONFIGURED")
        raw_id = request.data.get("photo_id") if isinstance(request.data, dict) else None
        if isinstance(raw_id, bool) or not isinstance(raw_id, (int, str)) or not str(raw_id).strip().isdigit():
            return error("Choisissez une photo.", "INVALID", status.HTTP_400_BAD_REQUEST)
        photo = photos.recent_photo(request.user.id, int(raw_id))
        if photo is None:
            return error(PHOTO_UNKNOWN, "PHOTO_UNKNOWN", status.HTTP_400_BAD_REQUEST)
        # Jamais d'autre adresse que images.pexels.com (ni débit, ni téléchargement).
        if not photo.get("_simulated") and not photos.is_allowed_image_url(photo.get("_download", "")):
            logger.warning("Photo %s refusée : adresse hors de images.pexels.com", photo.get("id"))
            return photo_error("PHOTO_FAILED")
        limited = quota_exceeded(request.user, "photo-import", PHOTO_IMPORT_MAX_PER_HOUR)
        if limited:
            return limited

        label = photo.get("alt") or f"Photo {photo['id']} de {photo.get('photographer') or 'Pexels'}"
        try:
            usage = ai_credits.debit(request.user, AIAction.COVER_PHOTO, target_label=label)
        except ai_credits.InsufficientCredits as exc:
            return insufficient(exc)
        count_use(request.user, "photo-import")

        try:
            content = photos.fetch_bytes(photo)
            stored = save_upload(request, photos.as_upload(content, photo["id"]), "image")
        except photos.PhotoError as exc:
            ai_credits.refund(usage, "PHOTO_FAILED")
            logger.warning("Import de la photo %s impossible (%s)", photo.get("id"), exc)
            return photo_error("PHOTO_FAILED")
        except Exception:
            logger.exception("Import de la photo %s : erreur inattendue", photo.get("id"))
            ai_credits.refund(usage, "PHOTO_FAILED")
            return photo_error("PHOTO_FAILED")
        if stored.status_code != status.HTTP_201_CREATED:
            logger.warning("Photo %s refusée par la validation des téléversements : %s",
                           photo.get("id"), stored.data.get("detail"))
            ai_credits.refund(usage, "PHOTO_FAILED")
            return photo_error("PHOTO_FAILED")

        ai_credits.succeed(usage, model="pexels")
        return Response({
            "url": stored.data["url"],
            "credit": photos.credit_line(photo),
            "credits_spent": usage.credits,
            "balance": ai_credits.balance(request.user.id),
        })
