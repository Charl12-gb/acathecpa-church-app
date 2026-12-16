"""
Who may manage whom.

    super_admin : everything, including other super admins, and the permanent
                  deletion of an account (never their own, never a super admin
                  account, never the data of other people).
    admin       : students, professors and other admins, never a super admin
                  account and never the super_admin role.

Un compte super administrateur ne peut jamais être supprimé (par personne) :
on peut seulement lui retirer ce rôle, s'il reste un autre super administrateur.
"""
from __future__ import annotations

from typing import Optional

from rest_framework import status

SUPER_ADMIN = "super_admin"
ADMIN = "admin"


def role_name(user) -> Optional[str]:
    role = getattr(user, "role", None)
    return role.name if role else None


def is_super_admin(user) -> bool:
    return bool(user and (getattr(user, "is_superuser", False) or role_name(user) == SUPER_ADMIN))


def is_last_active_super_admin(user) -> bool:
    """True if `user` is the only active super admin left."""
    from .models import User

    if role_name(user) != SUPER_ADMIN or not user.is_active:
        return False
    return not User.objects.filter(role__name=SUPER_ADMIN, is_active=True).exclude(pk=user.pk).exists()


def can_manage_user(actor, target) -> bool:
    """Edit, (de)activate or delete `target`."""
    if is_super_admin(actor):
        return True
    return role_name(target) != SUPER_ADMIN


def can_assign_role(actor, new_role_name: Optional[str]) -> bool:
    if not new_role_name:
        return True
    return is_super_admin(actor) or new_role_name != SUPER_ADMIN


SUPER_ADMIN_UNDELETABLE = "Le compte super administrateur ne peut pas être supprimé."
SELF_UNDELETABLE = "Vous ne pouvez pas supprimer votre propre compte."
ONLY_SUPER_ADMIN = "Seul un super administrateur peut supprimer ce compte."
HAS_HISTORY = (
    "Ce compte a un historique (inscriptions, paiements, certificats, cours ou contenus) : "
    "désactivez-le plutôt. Seul un super administrateur peut le supprimer définitivement."
)
TEACHES_COURSES = "Confiez d'abord ses cours à un autre professeur."
CONTENTS_BOUGHT = (
    "Des personnes ont acheté des contenus de ce compte : le supprimer effacerait leurs achats. "
    "Désactivez-le plutôt."
)
PAYMENTS_RECORDED = (
    "Ce compte a des paiements enregistrés : le supprimer effacerait la comptabilité. Désactivez-le plutôt."
)


def _courses_text(count: int) -> str:
    return f"{count} cours"


def deletion_refusal(actor, target, history: Optional[dict] = None) -> Optional[tuple[int, str, str]]:
    """
    Pourquoi `actor` ne peut pas supprimer `target` : (code HTTP, message, code
    court pour l'écran), ou None si la suppression est permise. Une suppression définitive ne touche
    jamais aux données des autres : on refuse tant que le compte enseigne des
    cours (inscriptions, paiements et certificats d'autres étudiants), que
    d'autres personnes ont acheté ses contenus, ou qu'il a des paiements réussis
    ou remboursés (la comptabilité et les revenus des formateurs).
    """
    if target.id == getattr(actor, "id", None):
        return status.HTTP_403_FORBIDDEN, SELF_UNDELETABLE, "self"
    if is_super_admin(target):
        return status.HTTP_403_FORBIDDEN, SUPER_ADMIN_UNDELETABLE, "super_admin"
    if not can_manage_user(actor, target):
        return status.HTTP_403_FORBIDDEN, ONLY_SUPER_ADMIN, "not_allowed"
    history = history if history is not None else account_history(target)
    if not any(history.values()):
        return None
    if not is_super_admin(actor):
        return status.HTTP_409_CONFLICT, HAS_HISTORY, "history"
    if history.get("courses"):
        return status.HTTP_409_CONFLICT, (
            f"Ce compte enseigne encore {_courses_text(history['courses'])} (page « Tous les cours »). "
            f"{TEACHES_COURSES}"
        ), "teaches_courses"
    if _contents_bought_by_others(target):
        return status.HTTP_409_CONFLICT, CONTENTS_BOUGHT, "contents_bought"
    if _recorded_payments(target):
        return status.HTTP_409_CONFLICT, PAYMENTS_RECORDED, "payments"
    return None


def _recorded_payments(user) -> bool:
    """Paiements qui comptent : réussis ou remboursés (les échoués et en attente non)."""
    from apps.payments.models import Payment, PaymentStatus

    return Payment.objects.filter(
        user=user, status__in=[PaymentStatus.COMPLETED, PaymentStatus.REFUNDED]).exists()


def _contents_bought_by_others(user) -> bool:
    from apps.payments.models import Payment

    return Payment.objects.filter(content__author=user).exclude(user=user).exists()


def account_history(user) -> dict:
    """What deleting `user` would destroy, by kind."""
    from apps.content.models import Content
    from apps.courses.models import Course
    from apps.enrollments.models import Certificate, Enrollment
    from apps.live_sessions.models import LiveSession
    from apps.payments.models import Payment

    return {
        "enrollments": Enrollment.objects.filter(user=user).count(),
        "payments": Payment.objects.filter(user=user).count(),
        "certificates": Certificate.objects.filter(user=user).count(),
        "courses": Course.objects.filter(instructor=user).count(),
        "course_enrollments": Enrollment.objects.filter(course__instructor=user).count(),
        "contents": Content.objects.filter(author=user).count(),
        "live_sessions": LiveSession.objects.filter(host=user).count(),
    }


def delete_account_with_data(user, actor=None) -> None:
    """
    Suppression définitive (super admin `actor`, après deletion_refusal) : le
    compte et SES données (ses inscriptions, paiements échoués ou en attente,
    certificats, contenus). Les données des autres ne sont jamais effacées :
      - un compte qui enseigne encore des cours, ou qui a des paiements réussis
        ou remboursés, est refusé avant d'arriver ici ;
      - ses sessions en direct d'un cours passent au formateur actuel du cours ;
      - ses autres sessions (ouvertes à tous) où d'autres personnes sont
        inscrites passent au super administrateur qui supprime : la session et
        les présences restent. Seules celles sans personne d'autre partent avec lui.
    Paiements et certificats sont protégés des cascades : on efface d'abord les siens.
    """
    from django.db import transaction
    from django.db.models import Exists, OuterRef

    from apps.courses.models import Course
    from apps.enrollments.models import Certificate
    from apps.live_sessions.models import LiveSession, LiveSessionAttendance
    from apps.payments.models import Payment

    with transaction.atomic():
        if Course.objects.filter(instructor=user).exists():
            raise ValueError("Le compte enseigne encore des cours.")
        if _recorded_payments(user):
            raise ValueError("Le compte a des paiements enregistrés.")
        sessions = LiveSession.objects.filter(host=user, course__isnull=False).exclude(course__instructor=user)
        for session in sessions.select_related("course"):
            session.host_id = session.course.instructor_id
            session.save(update_fields=["host"])
        others_attend = LiveSessionAttendance.objects.filter(live_session_id=OuterRef("pk")).exclude(user=user)
        shared = LiveSession.objects.filter(host=user).filter(Exists(others_attend))
        if shared.exists():
            if actor is None or getattr(actor, "pk", None) == user.pk:
                raise ValueError("Ses sessions suivies par d'autres personnes ont besoin d'un nouvel animateur.")
            shared.update(host=actor)
        Payment.objects.filter(user=user).delete()
        Certificate.objects.filter(user=user).delete()
        user.delete()
