"""
Live session endpoints (`/api/v1/live-sessions/`).

    GET    /                        sessions où l'on est invité (formations suivies ou
                                    enseignées, sessions ouvertes à tous)
    GET    /?scope=manage           sessions que l'on gère (animées ; toutes pour un admin),
                                    paginées : {results, count, counts}
    POST   /                        create_live_session (une formation, ou ouverte à tous)
    GET    /courses                 formations auxquelles rattacher une session
    GET    /course/{course_id}      list per course
    GET    /{id}/                   detail
    PUT    /{id}/                   update (host or admin) ; email si la date change
    DELETE /{id}/                   delete (host or admin) ; email si elle était à venir
    PATCH  /{id}/status             update status (scheduled/live/ended)
    POST   /{id}/reschedule         create a clone with a new schedule
    GET    /{id}/attendance         attendance summary
    POST   /{id}/join               Jitsi credentials + record join
    POST   /{id}/leave              record leave
"""
from __future__ import annotations

import logging

from django.conf import settings as dj_settings
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.courses.access import can_manage_course
from apps.courses.models import Course
from apps.enrollments.models import Enrollment
from apps.permissions.permissions import HasPermission

from . import jitsi, services
from .models import LiveSessionStatus
from .serializers import (
    LiveSessionCreateSerializer,
    LiveSessionRescheduleSerializer,
    LiveSessionSerializer,
    LiveSessionStatusUpdateSerializer,
    LiveSessionUpdateSerializer,
)

logger = logging.getLogger(__name__)

_can_attend = services.can_attend
_can_manage = services.can_manage


def _int_param(request, name: str, default: int, maximum: int) -> int:
    """Entier positif lu dans l'adresse ; valeur par défaut si absent ou invalide."""
    try:
        value = int(request.query_params.get(name, default))
    except (TypeError, ValueError):
        return default
    return min(max(value, 0), maximum)


def _with_notification(session, notification):
    """Session + résultat de l'email aux étudiants (null si aucun email n'était à envoyer)."""
    data = dict(LiveSessionSerializer(session).data)
    data["notification"] = notification
    return data


def _too_many_open_sessions():
    return Response(
        {"detail": services.OPEN_SESSIONS_LIMIT_MESSAGE},
        status=status.HTTP_429_TOO_MANY_REQUESTS,
    )


SESSION_NOT_FOUND = "Session introuvable."
# Shown to students: the configuration is the staff's business.
UNAVAILABLE_FOR_STUDENTS = "Session indisponible pour le moment, contactez le formateur."
# Shown to the trainers: no technical detail (it goes to the server logs).
UNCONFIGURED_FOR_STAFF = (
    "La visioconférence n'est pas encore configurée sur la plateforme. Prévenez l'administrateur."
)


def _string_to_response(result):
    """Translate a service-layer sentinel string to an HTTP error."""
    mapping = {
        "NotAuthorized": (
            status.HTTP_403_FORBIDDEN,
            "Seul l'animateur de la session ou un administrateur peut la gérer.",
        ),
        "NotAuthorizedToHost": (
            status.HTTP_403_FORBIDDEN,
            "Vous ne pouvez programmer des sessions que pour vos propres formations.",
        ),
        "CourseNotFound": (status.HTTP_404_NOT_FOUND, "Formation introuvable."),
        "HostUserNotFound": (status.HTTP_404_NOT_FOUND, "Animateur introuvable."),
    }
    code, msg = mapping.get(result, (status.HTTP_400_BAD_REQUEST, result))
    return Response({"detail": msg}, status=code)


class LiveSessionListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        # Permission for listing
        if not HasPermission.with_name("view_live_sessions_for_course")().has_permission(
            request, self
        ):
            self.permission_denied(request)

        skip = _int_param(request, "skip", 0, 1_000_000)
        limit = _int_param(request, "limit", 50, 100) or 50
        if request.query_params.get("scope") == "manage":
            # Liste de gestion : seulement les sessions que l'on peut gérer.
            wanted = request.query_params.get("status") or None
            if wanted not in (None, *LiveSessionStatus.values):
                wanted = None
            qs = services.manageable_sessions(request.user, wanted)
            counts = services.manageable_counts(request.user)
            return Response(
                {
                    "results": LiveSessionSerializer(qs[skip : skip + limit], many=True).data,
                    "count": counts[wanted] if wanted else counts["all"],
                    "counts": counts,
                }
            )
        # Sessions où l'on est invité comme participant.
        sessions = services.attendable_sessions(request.user)[skip : skip + limit]
        return Response(LiveSessionSerializer(sessions, many=True).data)

    def post(self, request):
        if not HasPermission.with_name("create_live_session")().has_permission(
            request, self
        ):
            self.permission_denied(request)

        serializer = LiveSessionCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if serializer.validated_data.get("open_to_all") and services.open_sessions_limit_reached(request.user):
            return _too_many_open_sessions()
        result = services.create_live_session(serializer.validated_data, request.user.id)
        if isinstance(result, str):
            return _string_to_response(result)
        notification = services.notify_students(result, services.SCHEDULED)
        return Response(_with_notification(result, notification), status=status.HTTP_201_CREATED)


class LiveSessionCourseOptionsView(APIView):
    """Formations proposées dans le formulaire : les siennes, toutes pour un admin."""

    permission_classes = [IsAuthenticated, HasPermission.with_name("create_live_session")]

    def get(self, request):
        return Response(
            [
                {
                    "id": course.id,
                    "title": course.title,
                    "status": course.status,
                    "instructor_name": course.instructor.name if course.instructor_id else None,
                }
                for course in services.course_options(request.user)
            ]
        )


class LiveSessionsForCourseView(APIView):
    permission_classes = [
        IsAuthenticated,
        HasPermission.with_name("view_live_sessions_for_course"),
    ]

    def get(self, request, course_id: int):
        course = Course.objects.filter(pk=course_id).first()
        if not course:
            return Response(
                {"detail": "Cours introuvable."},
                status=status.HTTP_404_NOT_FOUND,
            )
        if not can_manage_course(request.user, course) and not Enrollment.objects.filter(
            user_id=request.user.id, course_id=course_id
        ).exists():
            self.permission_denied(request, message="Vous n'êtes pas inscrit à ce cours.")
        skip = int(request.query_params.get("skip", 0))
        limit = int(request.query_params.get("limit", 20))
        sessions = services.get_live_sessions_for_course(course_id, skip, limit)
        return Response(LiveSessionSerializer(sessions, many=True).data)


class LiveSessionDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def _check_perm(self, request, perm: str):
        if not HasPermission.with_name(perm)().has_permission(request, self):
            self.permission_denied(request)

    def get(self, request, session_id: int):
        self._check_perm(request, "view_live_session_detail")
        session = services.get_live_session(session_id)
        if not session or not _can_attend(request.user, session):
            return Response(
                {"detail": SESSION_NOT_FOUND},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(LiveSessionSerializer(session).data)

    def put(self, request, session_id: int):
        self._check_perm(request, "edit_live_session")
        before = services.get_live_session(session_id)
        serializer = LiveSessionUpdateSerializer(
            data=request.data, partial=True,
            context={"session": before},
        )
        serializer.is_valid(raise_exception=True)
        previous_when = before.scheduled_for if before else None
        result = services.update_live_session(
            session_id, serializer.validated_data, request.user
        )
        if result is None:
            return Response(
                {"detail": SESSION_NOT_FOUND},
                status=status.HTTP_404_NOT_FOUND,
            )
        if isinstance(result, str):
            return _string_to_response(result)
        # Date ou heure changée d'une session programmée : « session déplacée ».
        # Au plus un email « déplacée » toutes les 10 minutes pour une même session.
        notification = None
        if result.status == LiveSessionStatus.SCHEDULED and result.scheduled_for != previous_when:
            notification = services.notify_moved(result, previous_when)
        return Response(_with_notification(result, notification))

    def delete(self, request, session_id: int):
        self._check_perm(request, "delete_live_session")
        session = services.get_live_session(session_id)
        if not session or not _can_attend(request.user, session):
            return Response(
                {"detail": SESSION_NOT_FOUND},
                status=status.HTTP_404_NOT_FOUND,
            )
        # Une session à venir est annulée : l'email est préparé avant la suppression.
        notice = None
        if _can_manage(request.user, session) and services.is_upcoming(session):
            notice = services.prepare_notice(session, services.CANCELLED)
        data = LiveSessionSerializer(session).data
        result = services.delete_live_session(session_id, request.user)
        if result is None:
            return Response(
                {"detail": SESSION_NOT_FOUND},
                status=status.HTTP_404_NOT_FOUND,
            )
        if isinstance(result, str):
            return _string_to_response(result)
        notification = services.send_notice(notice) if notice else None
        return Response({**data, "notification": notification})


class LiveSessionStatusView(APIView):
    permission_classes = [
        IsAuthenticated,
        HasPermission.with_name("edit_live_session"),
    ]

    def patch(self, request, session_id: int):
        serializer = LiveSessionStatusUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = services.update_live_session_status(
            session_id, serializer.validated_data["status"], request.user
        )
        if result is None:
            return Response(
                {"detail": SESSION_NOT_FOUND},
                status=status.HTTP_404_NOT_FOUND,
            )
        if isinstance(result, str):
            return _string_to_response(result)
        return Response(LiveSessionSerializer(result).data)


class LiveSessionRescheduleView(APIView):
    permission_classes = [
        IsAuthenticated,
        HasPermission.with_name("edit_live_session"),
    ]

    def post(self, request, session_id: int):
        serializer = LiveSessionRescheduleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        original = services.get_live_session(session_id)
        if original and original.open_to_all and _can_manage(request.user, original) \
                and services.open_sessions_limit_reached(request.user):
            return _too_many_open_sessions()
        result = services.reschedule_live_session(
            session_id, serializer.validated_data, request.user
        )
        if result is None:
            return Response(
                {"detail": SESSION_NOT_FOUND},
                status=status.HTTP_404_NOT_FOUND,
            )
        if isinstance(result, str):
            return _string_to_response(result)
        notification = services.notify_students(result, services.RESCHEDULED)
        return Response(_with_notification(result, notification), status=status.HTTP_201_CREATED)


class LiveSessionAttendanceView(APIView):
    permission_classes = [
        IsAuthenticated,
        HasPermission.with_name("view_live_session_detail"),
    ]

    def get(self, request, session_id: int):
        session = services.get_live_session(session_id)
        if session and not _can_manage(request.user, session):
            self.permission_denied(request)
        summary = services.get_attendance_summary(session_id)
        if summary is None:
            return Response(
                {"detail": SESSION_NOT_FOUND},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(summary)


class LiveSessionJoinView(APIView):
    permission_classes = [
        IsAuthenticated,
        HasPermission.with_name("view_live_session_detail"),
    ]

    def post(self, request, session_id: int):
        session = services.get_live_session(session_id)
        if not session:
            return Response(
                {"detail": SESSION_NOT_FOUND},
                status=status.HTTP_404_NOT_FOUND,
            )
        if not _can_attend(request.user, session):
            self.permission_denied(
                request, message="Inscrivez-vous à la formation pour rejoindre cette session."
            )
        if session.status == LiveSessionStatus.ENDED:
            return Response(
                {"detail": "Cette session est terminée."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not dj_settings.JITSI_APP_ID:
            # Le détail technique va dans les journaux du serveur, jamais à l'écran.
            logger.error(
                "Visioconférence non configurée : JITSI_APP_ID est vide (session %s).", session.id
            )
            staff = _can_manage(request.user, session)
            return Response(
                {"detail": UNCONFIGURED_FOR_STAFF if staff else UNAVAILABLE_FOR_STUDENTS},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        # Toujours le nom exact (généré) de la salle de cette session.
        room = services.ensure_room_name(session)
        services.record_join(session, request.user)
        domain = dj_settings.JITSI_DOMAIN
        return Response(
            {
                "app_id": dj_settings.JITSI_APP_ID,
                "domain": domain,
                "room": room,
                "url": f"https://{domain}/{dj_settings.JITSI_APP_ID}/{room}",
                "jwt": jitsi.token_for(request.user, room, moderator=_can_manage(request.user, session)),
                "uid": request.user.id,
            }
        )


class LiveSessionLeaveView(APIView):
    permission_classes = [
        IsAuthenticated,
        HasPermission.with_name("view_live_session_detail"),
    ]

    def post(self, request, session_id: int):
        if not services.get_live_session(session_id):
            return Response(
                {"detail": SESSION_NOT_FOUND},
                status=status.HTTP_404_NOT_FOUND,
            )
        services.record_leave(session_id, request.user)
        return Response({"detail": "Présence mise à jour."})
