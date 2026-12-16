"""Journal of sensitive back-office actions (roles, permissions, accounts)."""
from django.conf import settings
from django.db import models


class AuditAction(models.TextChoices):
    USER_CREATED = "user.created", "Compte créé par un administrateur"
    USER_UPDATED = "user.updated", "Profil modifié par un administrateur"
    USER_ROLE_CHANGED = "user.role_changed", "Changement de rôle"
    USER_DEACTIVATED = "user.deactivated", "Compte désactivé"
    USER_REACTIVATED = "user.reactivated", "Compte réactivé"
    USER_PASSWORD_RESET = "user.password_reset", "Mot de passe modifié par un administrateur"
    USER_DELETED = "user.deleted", "Compte supprimé"
    USER_DELETED_WITH_DATA = "user.deleted_with_data", "Compte supprimé définitivement avec ses données"
    ROLE_PERMISSION_GRANTED = "role.permission_granted", "Permission accordée à un rôle"
    ROLE_PERMISSION_REVOKED = "role.permission_revoked", "Permission retirée à un rôle"
    USER_PERMISSION_ADDED = "user.permission_override_added", "Dérogation ajoutée"
    USER_PERMISSION_REMOVED = "user.permission_override_removed", "Dérogation supprimée"
    CONTENT_STATUS_CHANGED = "content.status_changed", "Statut d'un contenu modifié"
    CONTENT_DELETED = "content.deleted", "Contenu supprimé"
    COURSE_STATUS_CHANGED = "course.status_changed", "Statut d'un cours modifié"
    COURSE_REASSIGNED = "course.reassigned", "Cours confié à un autre formateur"
    COURSE_DELETED = "course.deleted", "Cours supprimé"
    CERTIFICATE_SETTINGS_UPDATED = "settings.certificates_updated", "Signataire des certificats modifié"
    PROFESSOR_PROFILE_UPDATED = "professor.profile_updated", "Profil public d'un professeur modifié"
    TEAM_MEMBER_CREATED = "team.member_created", "Membre de l'équipe ajouté"
    TEAM_MEMBER_UPDATED = "team.member_updated", "Membre de l'équipe modifié"
    TEAM_MEMBER_DELETED = "team.member_deleted", "Membre de l'équipe supprimé"
    NEWSLETTER_EXPORTED = "users.newsletter_exported", "Export des abonnés aux actualités"
    CATEGORY_CREATED = "category.created", "Catégorie de cours créée"
    CATEGORY_UPDATED = "category.updated", "Catégorie de cours modifiée"
    CATEGORY_DELETED = "category.deleted", "Catégorie de cours supprimée"
    COURSE_QUIZ_ATTEMPT_GRANTED = "course.quiz_attempt_granted", "Tentative supplémentaire accordée à un test"
    AI_PLAN_CREATED = "ai.plan_created", "Abonnement IA créé"
    AI_PLAN_UPDATED = "ai.plan_updated", "Abonnement IA modifié"
    AI_PLAN_DELETED = "ai.plan_deleted", "Abonnement IA supprimé"
    AI_COSTS_UPDATED = "ai.costs_updated", "Coûts de l'assistant IA modifiés"


class AuditLog(models.Model):
    # The actor may be deleted later: keep their email as written.
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    actor_email = models.CharField(max_length=255, blank=True)
    action = models.CharField(max_length=64, choices=AuditAction.choices, db_index=True)
    target_type = models.CharField(max_length=32)
    target_id = models.CharField(max_length=64, blank=True)
    target_label = models.CharField(max_length=255, blank=True)
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "audit_logs"
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:  # pragma: no cover
        return f"{self.created_at:%Y-%m-%d %H:%M} {self.actor_email} {self.action} {self.target_label}"
