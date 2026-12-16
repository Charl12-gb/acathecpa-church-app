"""Users CRUD endpoints (mirrors FastAPI `user_router`)."""
from __future__ import annotations

import csv
import io

from django.http import HttpResponse
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.permissions.permissions import HasPermission, IsAdminRole

from apps.audit.models import AuditAction
from apps.audit.services import record
from config.academy_time import academy_localtime, academy_today

from . import hierarchy, services
from .models import User
from .serializers import RegisterSerializer, UserSerializer, UserUpdateSerializer, resolve_requested_role

# Profile edited by an administrator (string kept here: the audit app lists
# its labels, see apps/audit/models.AuditAction).
AUDIT_USER_UPDATED = "user.updated"
# Fields whose change is journaled (labels shown in the audit log).
AUDITED_FIELDS = {
    "name": "Nom", "email": "Email", "phone": "Téléphone", "country": "Pays", "birthdate": "Date de naissance",
    "avatar_url": "Photo",
}


# Une cellule qui commence par l'un de ces signes serait lue comme une formule
# par le tableur (=HYPERLINK(…), +…, -…, @…) : on la préfixe d'une apostrophe.
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def csv_safe(value) -> str:
    """Texte d'une cellule d'export, jamais interprété comme une formule."""
    text = "" if value is None else str(value)
    return f"'{text}" if text.startswith(FORMULA_PREFIXES) else text


class UserViewSet(viewsets.ModelViewSet):
    """
    list   -> view_any_user
    create -> create_user (compte créé par l'administration)
    retrieve -> view_any_user_profile_detail
    update / partial_update -> edit_any_user_profile_detail
    destroy -> delete_any_user (cannot delete self, never a super admin)
    newsletter_export -> administrateurs et super administrateurs
    """
    queryset = User.objects.select_related("role", "professor_profile").all()
    http_method_names = ["get", "post", "put", "patch", "delete", "head", "options"]

    permission_map = {
        "list": "view_any_user",
        "create": "create_user",
        "retrieve": "view_any_user_profile_detail",
        "update": "edit_any_user_profile_detail",
        "partial_update": "edit_any_user_profile_detail",
        "destroy": "delete_any_user",
        "deletion_impact": "delete_any_user",
    }

    filterset_fields = ["role__name", "is_active"]
    search_fields = ["email", "name", "phone"]
    ordering_fields = ["created_at", "email", "name"]

    def get_serializer_class(self):
        if self.action in {"update", "partial_update"}:
            return UserUpdateSerializer
        return UserSerializer

    def get_permissions(self):
        perm_name = self.permission_map.get(self.action)
        permission_classes = [IsAuthenticated]
        if perm_name:
            permission_classes.append(HasPermission.with_name(perm_name))
        if self.action == "newsletter_export":
            permission_classes.append(IsAdminRole)
        return [p() for p in permission_classes]

    def create(self, request, *args, **kwargs):
        """
        Compte créé depuis la page Utilisateurs. Avec un mot de passe saisi par
        l'admin, aucun email n'est envoyé (l'admin le communique) ; sans mot de
        passe, la personne reçoit une invitation pour le choisir.
        """
        # Le rôle enregistré, quel que soit le champ qui le porte (role_name, role
        # ou role_id) : deux rôles différents sont refusés, et c'est sur CE rôle
        # que porte la vérification « seul un super administrateur… ».
        role = resolve_requested_role(role_name=request.data.get("role_name"),
                                      other_name=request.data.get("role"),
                                      role_id=request.data.get("role_id"))
        requested_role = role.name if role else None
        if not hierarchy.can_assign_role(request.user, requested_role):
            raise PermissionDenied("Seul un super administrateur peut créer un compte super administrateur.")
        data = request.data.copy() if hasattr(request.data, "copy") else dict(request.data)
        for key in ("role", "role_id"):
            data.pop(key, None)
        data["role_name"] = requested_role or "student"
        serializer = RegisterSerializer(data=data, context={"can_assign_role": True, "actor": request.user})
        serializer.is_valid(raise_exception=True)
        password_given = bool(serializer.validated_data.get("password"))
        user = serializer.save()
        record(request.user, AuditAction.USER_CREATED, target_type="user", target_id=user.id,
               target_label=user.email, role=hierarchy.role_name(user))
        invitation_sent = services.welcome_account_created_by_admin(
            user, password_given=password_given, invited_by=request.user)
        payload = {**UserSerializer(user).data, "invitation_sent": invitation_sent}
        return Response(payload, status=status.HTTP_201_CREATED)

    def get_queryset(self):
        qs = super().get_queryset()
        role = self.request.query_params.get("role")
        if role and role.lower() != "all":
            qs = qs.filter(role__name=role)
        return qs

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        target = self.get_object()
        if not hierarchy.can_manage_user(request.user, target):
            raise PermissionDenied("Seul un super administrateur peut modifier ce compte.")
        serializer = self.get_serializer(target, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        # Le rôle réellement enregistré (« role » ou « role_id », jamais deux
        # rôles différents : voir UserUpdateSerializer.validate).
        new_role = serializer.requested_role.name if serializer.requested_role else None
        if not hierarchy.can_assign_role(request.user, new_role):
            raise PermissionDenied("Seul un super administrateur peut attribuer ce rôle.")
        deactivated = serializer.validated_data.get("is_active") is False
        leaves_super_admins = (new_role and new_role != hierarchy.SUPER_ADMIN) or deactivated
        if leaves_super_admins and hierarchy.is_last_active_super_admin(target):
            return Response(
                {"detail": "C'est le dernier super administrateur actif : nommez-en un autre avant de changer ce compte."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        before = (hierarchy.role_name(target), target.is_active,
                  {f: getattr(target, f) for f in AUDITED_FIELDS})
        serializer.save()
        target.refresh_from_db()
        self._audit_changes(request, target, before)
        return Response(serializer.data)

    def _audit_changes(self, request, target, before):
        old_role, was_active, old_values = before
        label = target.email
        changed = [AUDITED_FIELDS[f] for f, old in old_values.items() if getattr(target, f) != old]
        if changed:
            # Only the names of the fields: no personal data in the journal.
            record(request.user, AUDIT_USER_UPDATED, target_type="user", target_id=target.id,
                   target_label=label, fields=changed)
        if hierarchy.role_name(target) != old_role:
            record(request.user, AuditAction.USER_ROLE_CHANGED, target_type="user", target_id=target.id,
                   target_label=label, old=old_role, new=hierarchy.role_name(target))
        if target.is_active != was_active:
            record(request.user, AuditAction.USER_REACTIVATED if target.is_active else AuditAction.USER_DEACTIVATED,
                   target_type="user", target_id=target.id, target_label=label)
        if request.data.get("password"):
            record(request.user, AuditAction.USER_PASSWORD_RESET, target_type="user", target_id=target.id,
                   target_label=label)

    @action(detail=True, methods=["get"], url_path="deletion-impact")
    def deletion_impact(self, request, pk=None):
        """What a deletion would remove, whether the caller may do it, and why not."""
        target = self.get_object()
        history = hierarchy.account_history(target)
        has_history = any(history.values())
        refusal = hierarchy.deletion_refusal(request.user, target, history)
        return Response({
            "history": history,
            "has_history": has_history,
            "can_delete": refusal is None,
            # Message à afficher quand la suppression est refusée (sinon null), et son code :
            # self, super_admin, not_allowed, history, teaches_courses, contents_bought, payments.
            "reason": refusal[1] if refusal else None,
            "reason_code": refusal[2] if refusal else None,
            # Solution proposée à la place : désactiver le compte (il garde son historique).
            "can_deactivate": bool(
                target.is_active and target.id != request.user.id and not hierarchy.is_super_admin(target)
                and hierarchy.can_manage_user(request.user, target)
            ),
        })

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        history = hierarchy.account_history(instance)
        refusal = hierarchy.deletion_refusal(request.user, instance, history)
        if refusal:
            http_status, message, _code = refusal
            return Response({"detail": message}, status=http_status)
        data = UserSerializer(instance).data
        if hierarchy.is_super_admin(request.user) and any(history.values()):
            # Super admin : suppression définitive, avec les données du compte
            # (jamais celles des autres : voir hierarchy.deletion_refusal).
            record(request.user, AuditAction.USER_DELETED_WITH_DATA, target_type="user", target_id=instance.id,
                   target_label=instance.email, role=hierarchy.role_name(instance), history=history)
            hierarchy.delete_account_with_data(instance, actor=request.user)
            return Response(data)
        record(request.user, AuditAction.USER_DELETED, target_type="user", target_id=instance.id,
               target_label=instance.email, role=hierarchy.role_name(instance))
        instance.delete()
        return Response(data)

    @action(detail=False, methods=["get"], url_path="newsletter-export")
    def newsletter_export(self, request):
        """
        CSV des abonnés aux actualités (comptes actifs ayant coché la préférence),
        pour que l'académie envoie ses nouvelles avec son propre outil.
        Colonnes : nom, email, date d'inscription (heure de l'académie).
        """
        subscribers = User.objects.filter(is_active=True, notify_newsletter=True).order_by("name", "email")
        buffer = io.StringIO()
        # Point-virgule : séparateur attendu par les tableurs réglés en français.
        writer = csv.writer(buffer, delimiter=";")
        writer.writerow(["Nom", "Email", "Date d'inscription"])
        count = 0
        for user in subscribers:
            writer.writerow([csv_safe(user.name), csv_safe(user.email),
                             csv_safe(f"{academy_localtime(user.created_at):%d/%m/%Y}")])
            count += 1
        record(request.user, AuditAction.NEWSLETTER_EXPORTED, target_type="users",
               target_label="Abonnés aux actualités", count=count)
        # BOM : les accents s'affichent correctement à l'ouverture dans un tableur.
        response = HttpResponse("\ufeff" + buffer.getvalue(), content_type="text/csv; charset=utf-8")
        filename = f"abonnes-actualites-{academy_today():%Y-%m-%d}.csv"
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        response["X-Subscribers-Count"] = str(count)
        # Le site (autre adresse que l'API) doit pouvoir lire ces deux en-têtes.
        response["Access-Control-Expose-Headers"] = "Content-Disposition, X-Subscribers-Count"
        return response
