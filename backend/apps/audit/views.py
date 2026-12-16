from django.db.models import Q
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.hierarchy import ADMIN, is_super_admin, role_name
from apps.permissions.labels import permission_title

from .models import AuditLog


class AuditLogSerializer(serializers.ModelSerializer):
    action_label = serializers.CharField(source="get_action_display", read_only=True)

    class Meta:
        model = AuditLog
        fields = ("id", "created_at", "actor_email", "action", "action_label",
                  "target_type", "target_id", "target_label", "details")

    def to_representation(self, instance):
        data = super().to_representation(instance)
        details = data.get("details")
        # Libellé français de la permission (les anciennes lignes n'ont que le code).
        if isinstance(details, dict) and details.get("permission") and not details.get("permission_title"):
            data["details"] = {**details, "permission_title": permission_title(details["permission"],
                                                                            details["permission"])}
        return data


def can_read_audit_log(user) -> bool:
    """Admins and super admins read the journal; nobody edits it."""
    return is_super_admin(user) or role_name(user) == ADMIN


class AuditLogListView(APIView):
    """GET /audit-logs?action=&q=&limit= (admins and super admins, read only)."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not can_read_audit_log(request.user):
            raise PermissionDenied("Journal réservé à l'administration.")
        qs = AuditLog.objects.all()
        if action := request.query_params.get("action"):
            qs = qs.filter(action=action)
        if q := request.query_params.get("q"):
            qs = qs.filter(Q(actor_email__icontains=q) | Q(target_label__icontains=q))
        try:
            limit = int(request.query_params.get("limit", 200))
        except (TypeError, ValueError):
            limit = 200
        limit = max(1, min(limit, 1000))
        return Response(AuditLogSerializer(qs[:limit], many=True).data)
