from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from apps.audit.models import AuditAction
from apps.audit.services import record
from apps.permissions.permissions import IsAdminRole

from .models import TeamMember
from .serializers import TeamMemberSerializer

# Champs dont la modification est notée dans le journal (libellés affichés).
AUDITED_FIELDS = {
    "name": "Nom", "title": "Fonction", "photo_url": "Photo", "bio": "Biographie",
    "social_links": "Réseaux sociaux", "order": "Ordre d'affichage", "is_active": "Affiché sur l'accueil",
}


def _is_admin(user) -> bool:
    role = getattr(user, "role", None) if user and user.is_authenticated else None
    return bool(role and role.name in ("admin", "super_admin"))


class TeamMemberViewSet(viewsets.ModelViewSet):
    """
    GET /team/          public : uniquement les membres affichés sur l'accueil,
                        quel que soit le visiteur (même un admin connecté).
    GET /team/manage    administration : tous les membres, masqués compris.
    Écritures réservées à l'administration, notées dans le journal.
    """

    queryset = TeamMember.objects.all()
    serializer_class = TeamMemberSerializer
    search_fields = ["name", "title"]
    ordering_fields = ["order", "name", "created_at"]

    def get_permissions(self):
        if self.action in {"list", "retrieve"}:
            return [AllowAny()]
        return [IsAuthenticated(), IsAdminRole()]

    def get_queryset(self):
        qs = super().get_queryset()
        if self.action == "list":
            return qs.filter(is_active=True)
        if self.action == "retrieve" and not _is_admin(self.request.user):
            # Un membre masqué n'existe pas pour le public ; l'admin l'ouvre pour le modifier.
            return qs.filter(is_active=True)
        return qs

    @action(detail=False, methods=["get"], url_path="manage")
    def manage(self, request):
        """Liste complète pour la page d'administration « Notre équipe »."""
        members = self.filter_queryset(TeamMember.objects.all())
        return Response(self.get_serializer(members, many=True).data)

    def perform_create(self, serializer):
        member = serializer.save()
        record(self.request.user, AuditAction.TEAM_MEMBER_CREATED, target_type="team_member",
               target_id=member.id, target_label=member.name)

    def perform_update(self, serializer):
        before = {f: getattr(serializer.instance, f) for f in AUDITED_FIELDS}
        member = serializer.save()
        changed = [label for f, label in AUDITED_FIELDS.items() if getattr(member, f) != before[f]]
        if changed:
            record(self.request.user, AuditAction.TEAM_MEMBER_UPDATED, target_type="team_member",
                   target_id=member.id, target_label=member.name, fields=changed)

    def perform_destroy(self, instance):
        record(self.request.user, AuditAction.TEAM_MEMBER_DELETED, target_type="team_member",
               target_id=instance.id, target_label=instance.name)
        instance.delete()
