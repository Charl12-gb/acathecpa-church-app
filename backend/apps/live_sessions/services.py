"""Service layer for live sessions + attendance tracking."""
from __future__ import annotations

import logging

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import List, Optional, Union

from django.db.models import Count, Q
from django.utils import timezone

from apps.courses.models import Course
from config.academy_time import format_academy_datetime

from . import jitsi
from .models import LiveSession, LiveSessionAttendance, LiveSessionStatus

logger = logging.getLogger(__name__)


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _is_admin(user) -> bool:
    role = getattr(user, "role", None)
    return bool(role and role.name in ("admin", "super_admin"))


def _generate_meeting_room_name(course_id: Optional[int] = None) -> str:
    """Nom de salle généré par l'API (jamais choisi par l'animateur)."""
    return jitsi.new_room_name()


def ensure_room_name(session: LiveSession) -> str:
    """
    Nom de salle valide de la session. Un ancien nom (choisi à la main, ou d'un
    ancien format) est remplacé au moment de rejoindre ; si deux personnes
    rejoignent en même temps, une seule remplace le nom et l'autre le relit.
    """
    if jitsi.is_valid_room_name(session.meeting_room_name):
        return session.meeting_room_name
    old = session.meeting_room_name
    new = jitsi.new_room_name()
    updated = LiveSession.objects.filter(pk=session.pk, meeting_room_name=old).update(meeting_room_name=new)
    if not updated:
        # Une autre requête a déjà remplacé le nom : on relit la session.
        new = ensure_room_name(LiveSession.objects.get(pk=session.pk))
    session.meeting_room_name = new
    return new


def _duration_seconds(start: Optional[datetime], end: Optional[datetime] = None) -> int:
    if not start:
        return 0
    end = end or timezone.now()
    return max(int((end - start).total_seconds()), 0)


def _close_active_attendances(session: LiveSession, closed_at: datetime) -> None:
    for att in session.attendances.filter(is_present=True):
        if att.last_joined_at:
            att.total_duration_seconds = (att.total_duration_seconds or 0) + _duration_seconds(
                att.last_joined_at, closed_at
            )
        att.last_left_at = closed_at
        att.is_present = False
        att.save(update_fields=["total_duration_seconds", "last_left_at", "is_present"])


# --------------------------------------------------------------------------- #
# CRUD
# --------------------------------------------------------------------------- #
# Champs qu'un animateur peut fixer (jamais la salle, l'animateur ou les horodatages).
CREATE_FIELDS = ("title", "description", "scheduled_for", "duration_minutes", "status")
UPDATE_FIELDS = ("title", "description", "scheduled_for", "duration_minutes", "status")

# Limites contre les envois groupés répétés (décision du 16/12).
OPEN_SESSIONS_PER_HOUR = 5
MOVED_EMAIL_INTERVAL = timedelta(minutes=10)
OPEN_SESSIONS_LIMIT_MESSAGE = (
    f"Vous avez déjà programmé {OPEN_SESSIONS_PER_HOUR} sessions ouvertes à tous au cours de "
    "la dernière heure. Réessayez un peu plus tard."
)


def open_sessions_limit_reached(user) -> bool:
    """Au plus 5 sessions ouvertes à tous par heure et par professeur ; pas de limite pour un admin."""
    if _is_admin(user):
        return False
    since = timezone.now() - timedelta(hours=1)
    recent = LiveSession.objects.filter(host_id=user.id, open_to_all=True, created_at__gte=since).count()
    return recent >= OPEN_SESSIONS_PER_HOUR

def create_live_session(
    payload: dict, host_id: int
) -> Union[LiveSession, str]:
    course_id = payload.get("course_id")
    if course_id:
        course = Course.objects.filter(pk=course_id).first()
        if not course:
            return "CourseNotFound"
        # Need the host instance for admin check
        from django.contrib.auth import get_user_model

        host = get_user_model().objects.filter(pk=host_id).select_related("role").first()
        if not host:
            return "HostUserNotFound"
        if course.instructor_id != host_id and not _is_admin(host):
            return "NotAuthorizedToHost"

    data = {k: v for k, v in payload.items() if k in CREATE_FIELDS}
    data["course_id"] = course_id or None
    # Ouverte à tous seulement sans formation (les inscrits d'une formation sinon).
    data["open_to_all"] = bool(payload.get("open_to_all")) and not course_id
    # La salle est toujours générée ici : un nom choisi (« * »…) est ignoré.
    data["meeting_room_name"] = _generate_meeting_room_name()

    session = LiveSession.objects.create(host_id=host_id, **data)
    return session


def get_live_session(session_id: int) -> Optional[LiveSession]:
    return (
        LiveSession.objects.filter(pk=session_id)
        .select_related("host", "course")
        .first()
    )


def manageable_sessions(user, status: Optional[str] = None):
    """Sessions que l'utilisateur peut gérer : toutes pour un admin, sinon celles qu'il anime."""
    qs = LiveSession.objects.select_related("host", "course")
    if not _is_admin(user):
        qs = qs.filter(host_id=user.id)
    if status:
        qs = qs.filter(status=status)
    return qs.order_by("-scheduled_for", "-id")


def manageable_counts(user) -> dict:
    """Nombre de sessions gérables, en tout et par statut (onglets de la liste de gestion)."""
    qs = manageable_sessions(user)
    counts = {value: 0 for value, _ in LiveSessionStatus.choices}
    for row in qs.order_by().values("status").annotate(n=Count("id")):
        counts[row["status"]] = row["n"]
    counts["all"] = sum(counts.values())
    return counts


def attendable_sessions(user):
    """
    Sessions auxquelles l'utilisateur est invité comme participant : celles des
    formations qu'il suit ou qu'il enseigne, et celles ouvertes à tous. Celles
    qu'il anime se gèrent depuis la liste de gestion.
    """
    return (
        LiveSession.objects.filter(
            Q(open_to_all=True)
            | Q(course__enrollments__user_id=user.id)
            | Q(course__instructor_id=user.id)
        )
        .exclude(host_id=user.id)
        .distinct()
        .select_related("host", "course")
        .order_by("-scheduled_for", "-id")
    )


def can_attend(user, session: LiveSession) -> bool:
    """Animateur, admins, sessions ouvertes à tous, inscrits et formateur de la formation."""
    if _is_admin(user) or session.host_id == user.id or session.open_to_all:
        return True
    if not session.course_id:
        return False
    if session.course and session.course.instructor_id == user.id:
        return True
    from apps.enrollments.models import Enrollment

    return Enrollment.objects.filter(user_id=user.id, course_id=session.course_id).exists()


def can_manage(user, session: LiveSession) -> bool:
    return _is_admin(user) or session.host_id == user.id


def course_options(user):
    """Formations auxquelles l'utilisateur peut rattacher une session (toutes pour un admin)."""
    qs = Course.objects.select_related("instructor")
    if not _is_admin(user):
        qs = qs.filter(instructor_id=user.id)
    return qs.order_by("title", "id")


def get_live_sessions_for_course(course_id: int, skip: int = 0, limit: int = 100):
    return list(
        LiveSession.objects.filter(course_id=course_id)
        .select_related("host", "course")
        .order_by("-scheduled_for")[skip : skip + limit]
    )


def update_live_session(
    session_id: int, payload: dict, current_user
) -> Union[LiveSession, str, None]:
    session = get_live_session(session_id)
    if not session:
        return None
    if session.host_id != current_user.id and not _is_admin(current_user):
        return "NotAuthorized"
    for field, value in payload.items():
        if field in UPDATE_FIELDS:
            setattr(session, field, value)
    session.save()
    return session


def update_live_session_status(
    session_id: int, new_status: str, current_user
) -> Union[LiveSession, str, None]:
    session = get_live_session(session_id)
    if not session:
        return None
    if session.host_id != current_user.id and not _is_admin(current_user):
        return "NotAuthorized"

    now = timezone.now()
    if new_status == LiveSessionStatus.LIVE:
        session.actual_started_at = session.actual_started_at or now
        session.actual_ended_at = None
    elif new_status == LiveSessionStatus.ENDED:
        session.actual_started_at = session.actual_started_at or now
        session.actual_ended_at = now
        _close_active_attendances(session, now)

    session.status = new_status
    session.save()
    return session


def delete_live_session(
    session_id: int, current_user
) -> Union[LiveSession, str, None]:
    session = get_live_session(session_id)
    if not session:
        return None
    if session.host_id != current_user.id and not _is_admin(current_user):
        return "NotAuthorized"
    session.delete()
    return session


def reschedule_live_session(
    session_id: int, payload: dict, current_user
) -> Union[LiveSession, str, None]:
    """Create a NEW session cloned from the original, scheduled at a new date."""
    session = get_live_session(session_id)
    if not session:
        return None
    if session.host_id != current_user.id and not _is_admin(current_user):
        return "NotAuthorized"

    cloned = LiveSession.objects.create(
        course_id=session.course_id,
        open_to_all=session.open_to_all,
        title=payload.get("title") or session.title,
        description=payload.get("description")
        if payload.get("description") is not None
        else session.description,
        scheduled_for=payload["scheduled_for"],
        duration_minutes=payload.get("duration_minutes") or session.duration_minutes,
        host_id=session.host_id,
        status=LiveSessionStatus.SCHEDULED,
        meeting_room_name=_generate_meeting_room_name(),
    )
    return cloned


# --------------------------------------------------------------------------- #
# Attendance
# --------------------------------------------------------------------------- #
def record_join(session: LiveSession, user) -> LiveSessionAttendance:
    now = timezone.now()
    attendance, created = LiveSessionAttendance.objects.get_or_create(
        live_session=session,
        user=user,
        defaults={
            "first_joined_at": now,
            "last_joined_at": now,
            "join_count": 1,
            "is_present": True,
        },
    )
    if not created and not attendance.is_present:
        attendance.first_joined_at = attendance.first_joined_at or now
        attendance.last_joined_at = now
        attendance.join_count = (attendance.join_count or 0) + 1
        attendance.is_present = True
        attendance.save()

    if session.status == LiveSessionStatus.LIVE and not session.actual_started_at:
        session.actual_started_at = now
        session.save(update_fields=["actual_started_at"])
    return attendance


def record_leave(session_id: int, user) -> Optional[LiveSessionAttendance]:
    attendance = LiveSessionAttendance.objects.filter(
        live_session_id=session_id, user=user
    ).first()
    if not attendance:
        return None
    if attendance.is_present and attendance.last_joined_at:
        now = timezone.now()
        attendance.total_duration_seconds = (
            attendance.total_duration_seconds or 0
        ) + _duration_seconds(attendance.last_joined_at, now)
        attendance.last_left_at = now
        attendance.is_present = False
        attendance.save()
    return attendance


def get_attendance_summary(session_id: int) -> Optional[dict]:
    session = (
        LiveSession.objects.filter(pk=session_id)
        .prefetch_related("attendances__user")
        .first()
    )
    if not session:
        return None

    # L'animateur n'est pas un participant : ni dans la liste, ni dans le taux.
    host_id = session.host_id
    enrolled_ids: Optional[set] = None
    if session.course_id and not session.open_to_all:
        from apps.enrollments.models import Enrollment

        enrolled_ids = set(
            Enrollment.objects.filter(course_id=session.course_id)
            .exclude(user_id=host_id)
            .values_list("user_id", flat=True)
        )

    attendees = []
    rows = [att for att in session.attendances.all() if att.user_id != host_id]
    rows.sort(key=lambda r: (r.first_joined_at is None, r.first_joined_at or session.scheduled_for))
    for att in rows:
        total = att.total_duration_seconds or 0
        if att.is_present and att.last_joined_at:
            total += _duration_seconds(att.last_joined_at)
        attendees.append(
            {
                "user_id": att.user_id,
                "user_name": getattr(att.user, "name", None),
                "user_email": getattr(att.user, "email", None),
                "first_joined_at": att.first_joined_at,
                "last_joined_at": att.last_joined_at,
                "last_left_at": att.last_left_at,
                "total_duration_seconds": total,
                "join_count": att.join_count or 0,
                "is_present": att.is_present,
            }
        )

    unique = len(attendees)
    present = sum(1 for a in attendees if a["is_present"])
    # Taux = inscrits venus / inscrits (jamais plus de 100 %). Pas de taux pour une
    # session ouverte à tous (ni pour une formation sans inscrit) : pas de dénominateur.
    expected_attendees = len(enrolled_ids) if enrolled_ids is not None else None
    enrolled_attendees = None
    rate = None
    if enrolled_ids is not None:
        enrolled_attendees = sum(1 for a in attendees if a["user_id"] in enrolled_ids)
        if expected_attendees:
            rate = round(enrolled_attendees / expected_attendees * 100, 2)

    return {
        "session_id": session.id,
        "title": session.title,
        "status": session.status,
        "open_to_all": session.open_to_all,
        "scheduled_for": session.scheduled_for,
        "planned_duration_minutes": session.duration_minutes,
        "actual_started_at": session.actual_started_at,
        "actual_ended_at": session.actual_ended_at,
        "actual_duration_seconds": _duration_seconds(
            session.actual_started_at, session.actual_ended_at
        ),
        "unique_attendees": unique,
        "present_count": present,
        "expected_attendees": expected_attendees,
        "enrolled_attendees": enrolled_attendees,
        "attendance_rate": rate,
        "attendees": attendees,
    }


# --------------------------------------------------------------------------- #
# Notifications
# --------------------------------------------------------------------------- #
# Emails envoyés aux étudiants : session programmée, déplacée, annulée, reprogrammée.
SCHEDULED = "scheduled"
MOVED = "moved"
CANCELLED = "cancelled"
RESCHEDULED = "rescheduled"

# Les serveurs d'envoi limitent le nombre de destinataires par message.
EMAIL_BATCH_SIZE = 50
DEFAULT_DURATION_MINUTES = 60


@dataclass
class Notice:
    session_id: Optional[int]
    subject: str
    body: str
    recipients: List[str] = field(default_factory=list)


def is_upcoming(session: LiveSession, now: Optional[datetime] = None) -> bool:
    """Programmée et pas encore finie (heure prévue + durée) : les étudiants l'attendent."""
    if session.status != LiveSessionStatus.SCHEDULED:
        return False
    now = now or timezone.now()
    duration = timedelta(minutes=session.duration_minutes or DEFAULT_DURATION_MINUTES)
    return session.scheduled_for + duration > now


def session_recipients(session: LiveSession) -> List[str]:
    """
    Étudiants à prévenir, seulement ceux qui acceptent ces emails (préférences du
    profil) : les inscrits de la formation, ou tous les étudiants actifs pour une
    session ouverte à tous.
    """
    from django.contrib.auth import get_user_model

    users = get_user_model().objects.filter(is_active=True, notify_live_sessions=True)
    if session.open_to_all:
        users = users.filter(role__name="student")
    elif session.course_id:
        users = users.filter(enrollments__course_id=session.course_id)
    else:
        return []
    return list(
        users.exclude(email="")
        .exclude(pk=session.host_id)
        .order_by("email")
        .values_list("email", flat=True)
        .distinct()
    )


def prepare_notice(
    session: LiveSession, kind: str, previous_scheduled_for: Optional[datetime] = None
) -> Notice:
    """Sujet, texte et destinataires, calculés avant une suppression éventuelle."""
    from django.conf import settings

    when = format_academy_datetime(session.scheduled_for)
    duration = f" ({session.duration_minutes} min)" if session.duration_minutes else ""
    if session.open_to_all:
        what = f"La session en direct « {session.title} » (ouverte à tous)"
    elif session.course_id and session.course:
        what = f"La session en direct « {session.title} » de la formation « {session.course.title} »"
    else:
        what = f"La session en direct « {session.title} »"

    if kind == CANCELLED:
        subject = f"Session en direct annulée : {session.title}"
        sentence = f"{what}, prévue le {when}, est annulée."
        link = f"Retrouvez les autres sessions dans votre espace : {settings.FRONTEND_URL}/my-live-sessions"
    else:
        if kind == MOVED:
            subject = f"Session en direct déplacée : {session.title}"
            sentence = f"{what} est déplacée : elle aura lieu le {when}{duration}"
            if previous_scheduled_for:
                sentence += f", au lieu du {format_academy_datetime(previous_scheduled_for)}"
            sentence += "."
        elif kind == RESCHEDULED:
            subject = f"Session en direct reprogrammée : {session.title}"
            sentence = f"{what} a été reprogrammée le {when}{duration}."
        else:
            subject = f"Session en direct : {session.title}"
            sentence = f"{what} est programmée le {when}{duration}."
        link = (
            "Rejoignez-la depuis votre espace : "
            f"{settings.FRONTEND_URL}/my-live-sessions?session={session.id}"
        )
    body = f"Bonjour,\n\n{sentence}\n\n{link}\n\nL'équipe {settings.PROJECT_NAME}"
    return Notice(session.id, subject, body, session_recipients(session))


def send_notice(notice: Notice) -> dict:
    """
    Envoie l'email, sans jamais bloquer l'action sur la session. Renvoie
    {"sent": nombre d'étudiants prévenus, "failed": vrai si un envoi a échoué}.
    """
    from django.conf import settings
    from django.core.mail import EmailMessage, get_connection

    if not notice.recipients:
        return {"sent": 0, "failed": False}
    sent, failed = 0, False
    try:
        connection = get_connection(fail_silently=False)
        connection.open()
    except Exception as exc:  # noqa: BLE001 - email must never block the session
        logger.error("Live session notification failed for session %s: %s", notice.session_id, exc)
        return {"sent": 0, "failed": True}
    try:
        for start in range(0, len(notice.recipients), EMAIL_BATCH_SIZE):
            batch = notice.recipients[start : start + EMAIL_BATCH_SIZE]
            try:
                # Adresse de l'académie en destinataire, étudiants en copie cachée :
                # ils ne voient pas les adresses des autres (voulu).
                EmailMessage(
                    subject=notice.subject,
                    body=notice.body,
                    from_email=f"{settings.EMAIL_FROM_NAME} <{settings.DEFAULT_FROM_EMAIL}>",
                    to=[settings.DEFAULT_FROM_EMAIL],
                    bcc=batch,
                    connection=connection,
                ).send(fail_silently=False)
                sent += len(batch)
            except Exception as exc:  # noqa: BLE001
                failed = True
                logger.error(
                    "Live session notification failed for session %s: %s", notice.session_id, exc
                )
    finally:
        try:
            connection.close()
        except Exception:  # noqa: BLE001
            pass
    return {"sent": sent, "failed": failed}


def notify_students(
    session: LiveSession, kind: str, previous_scheduled_for: Optional[datetime] = None
) -> dict:
    return send_notice(prepare_notice(session, kind, previous_scheduled_for))


def notify_moved(session: LiveSession, previous_scheduled_for: Optional[datetime]) -> dict:
    """
    Email « session déplacée », au plus un toutes les 10 minutes pour une même
    session : sinon {"sent": 0, "failed": False, "throttled": True}.
    """
    notice = prepare_notice(session, MOVED, previous_scheduled_for)
    if not notice.recipients:
        return {"sent": 0, "failed": False}
    now = timezone.now()
    # Réservation atomique du créneau : deux modifications simultanées n'envoient qu'un email.
    claimed = (
        LiveSession.objects.filter(pk=session.pk)
        .filter(Q(moved_notified_at__isnull=True) | Q(moved_notified_at__lte=now - MOVED_EMAIL_INTERVAL))
        .update(moved_notified_at=now)
    )
    if not claimed:
        return {"sent": 0, "failed": False, "throttled": True}
    result = send_notice(notice)
    if result["failed"] and not result["sent"]:
        # Rien n'est parti : le prochain changement pourra prévenir les étudiants.
        LiveSession.objects.filter(pk=session.pk, moved_notified_at=now).update(moved_notified_at=None)
    return result


def notify_enrolled_students(session: LiveSession, rescheduled: bool) -> int:
    """Email « programmée » / « reprogrammée ». Renvoie le nombre d'étudiants prévenus."""
    return notify_students(session, RESCHEDULED if rescheduled else SCHEDULED)["sent"]
