"""
Content endpoints (articles + podcasts).

Mounted at `/api/v1/contents/`.

    POST   /                  create_content
    GET    /                  public                 (published only)
    GET    /user              view_own_content
    GET    /{id}/             public                 (drafts: author, admins, buyers)
    PUT    /{id}/             edit_own_content       (+ ownership)
    PATCH  /{id}/             edit_own_content       (+ ownership)
    DELETE /{id}/             delete_own_content     (+ ownership ; refused once bought)
    POST   /{id}/publish/     publish_own_content    (+ ownership)
"""
from __future__ import annotations

from django.db.models import ProtectedError, Q
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from apps.audit.models import AuditAction
from apps.audit.services import record
from apps.permissions.permissions import HasPermission

from . import services
from .models import Content, ContentStatus
from .serializers import ContentSerializer, ContentWriteSerializer


NOT_PUBLISHED = "Ce contenu n'est pas publié."


def _is_admin(user) -> bool:
    role = getattr(user, "role", None)
    return bool(role and role.name in ("admin", "super_admin"))


def _assert_can_edit(user, content: Content) -> None:
    if user.is_superuser or _is_admin(user):
        return
    if content.author_id == user.id:
        return
    raise PermissionDenied("Vous n'êtes pas autorisé à modifier ce contenu : seul son auteur ou un administrateur peut le faire.")


class ContentViewSet(viewsets.ModelViewSet):
    queryset = Content.objects.select_related("author").all()

    permission_map = {
        # list and retrieve are public
        "create": "create_content",
        "update": "edit_own_content",
        "partial_update": "edit_own_content",
        "destroy": "delete_own_content",
        "publish": "publish_own_content",
        "user": "view_own_content",
        "all_contents": None,
    }

    filterset_fields = ["type", "status", "is_premium"]
    search_fields = ["title", "description"]
    ordering_fields = ["created_at", "updated_at", "published_at", "title"]

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return ContentWriteSerializer
        return ContentSerializer

    def get_permissions(self):
        # Public read access for list/retrieve (anonymous users see published only).
        if self.action in {"list", "retrieve"}:
            return [AllowAny()]
        permission_classes = [IsAuthenticated]
        perm_name = self.permission_map.get(self.action)
        if perm_name:
            permission_classes.append(HasPermission.with_name(perm_name))
        return [p() for p in permission_classes]

    def get_queryset(self):
        qs = super().get_queryset()
        if self.action == "list":
            # Public listing: published only, most recently published first.
            qs = qs.filter(status=ContentStatus.PUBLISHED).order_by("-published_at", "-created_at")
        return qs

    def list(self, request, *args, **kwargs):
        """Public listing: a premium item keeps its body and media for its author and buyers only."""
        response = super().list(request, *args, **kwargs)
        rows = response.data["results"] if isinstance(response.data, dict) else response.data
        user = request.user
        paid_ids: set = set()
        if user.is_authenticated:
            from apps.payments.models import Payment, PaymentStatus

            paid_ids = set(
                Payment.objects.filter(user=user, status=PaymentStatus.COMPLETED, content__isnull=False)
                .values_list("content_id", flat=True)
            )
        for row in rows:
            locked = row.get("is_premium") and row.get("author_id") != getattr(user, "id", None) \
                and row["id"] not in paid_ids
            if locked:
                row["content_body"] = None
                row["media_url"] = None
            row["requires_payment"] = bool(locked)
        return response

    @action(detail=False, methods=["get"], url_path="all")
    def all_contents(self, request):
        """Admins: every article and podcast, drafts included, any author."""
        if not _is_admin(request.user) and not request.user.is_superuser:
            raise PermissionDenied("Réservé aux administrateurs.")
        qs = Content.objects.select_related("author").order_by("-updated_at")
        if status_filter := request.query_params.get("status"):
            qs = qs.filter(status=status_filter)
        if type_filter := request.query_params.get("type"):
            qs = qs.filter(type=type_filter)
        if q := request.query_params.get("q"):
            qs = qs.filter(Q(title__icontains=q) | Q(author__name__icontains=q) | Q(author__email__icontains=q))
        return Response(ContentSerializer(qs, many=True).data)

    def perform_update(self, serializer):
        old_status = serializer.instance.status
        content = serializer.save()
        # Moderation of someone else's post is logged for super admins.
        if content.author_id != self.request.user.id and content.status != old_status:
            record(self.request.user, AuditAction.CONTENT_STATUS_CHANGED, target_type="content",
                   target_id=content.id, target_label=content.title, old=old_status, new=content.status)

    def perform_destroy(self, instance):
        content_id, title = instance.id, instance.title
        author_email = getattr(instance.author, "email", "")
        services.delete_content(instance)
        # Recorded once the deletion really happened.
        if instance.author_id != self.request.user.id:
            record(self.request.user, AuditAction.CONTENT_DELETED, target_type="content",
                   target_id=content_id, target_label=title, author=author_email)

    def perform_create(self, serializer):
        serializer.save(author=self.request.user)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        # The full content (id, dates, author), not only the fields sent.
        return Response(ContentSerializer(serializer.instance).data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        _assert_can_edit(request.user, instance)
        serializer = self.get_serializer(instance, data=request.data, partial=kwargs.pop("partial", False))
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        return Response(ContentSerializer(serializer.instance).data)

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        _assert_can_edit(request.user, instance)
        # A bought content stays (its buyers keep it): it can only be unpublished.
        refusal = services.deletion_refusal(instance)
        if refusal:
            return Response({"detail": refusal}, status=status.HTTP_400_BAD_REQUEST)
        try:
            self.perform_destroy(instance)
        except ProtectedError:
            # A purchase started meanwhile: its payment is kept, so is the content.
            return Response({"detail": services.PURCHASE_IN_PROGRESS}, status=status.HTTP_400_BAD_REQUEST)
        return Response(status=status.HTTP_204_NO_CONTENT)

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        user = request.user
        is_authed = user.is_authenticated
        is_owner = is_authed and user.id == instance.author_id
        is_admin = is_authed and _is_admin(user)

        from apps.payments.services import has_completed_content_payment

        paid = is_authed and not (is_owner or is_admin) and has_completed_content_payment(user.id, instance.id)

        # Drafts: only the author and admins can view them, and the buyers of a
        # premium content unpublished after their purchase (they keep it).
        if instance.status == ContentStatus.DRAFT and not (is_owner or is_admin or paid):
            raise PermissionDenied(NOT_PUBLISHED)

        data = self.get_serializer(instance).data

        # Premium gate: redact body if user has not paid.
        # The author and admins (who may edit it) see everything.
        if instance.is_premium and not (is_owner or is_admin):
            if not paid:
                data["content_body"] = None
                data["media_url"] = None
                data["requires_payment"] = True
            else:
                data["requires_payment"] = False
        else:
            data["requires_payment"] = False

        return Response(data)

    @action(detail=True, methods=["post"], url_path="publish")
    def publish(self, request, pk=None):
        content = self.get_object()
        _assert_can_edit(request.user, content)
        content.status = ContentStatus.PUBLISHED
        content.save(update_fields=["status", "updated_at"])
        return Response(ContentSerializer(content).data)

    @action(detail=False, methods=["get"], url_path="user")
    def user(self, request):
        status_filter = request.query_params.get("status")
        qs = Content.objects.filter(author=request.user).select_related("author")
        if status_filter:
            qs = qs.filter(status=status_filter)
        page = self.paginate_queryset(qs)
        serializer = ContentSerializer(page or qs, many=True)
        return (
            self.get_paginated_response(serializer.data)
            if page is not None
            else Response(serializer.data)
        )
