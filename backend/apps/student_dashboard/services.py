"""
Student dashboard service layer.

Important translation note vs the FastAPI source:
the original code reads `CourseLesson.is_completed` (a global flag).
In our Django port, lesson completion is per-user and lives in
`enrollments.Enrollment.completed_lessons` (JSON list of lesson IDs).
All queries below are adapted accordingly.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Iterable, List, Optional

from django.utils import timezone

from apps.courses.models import Course, CourseLesson, CourseStatus
from apps.enrollments.models import Certificate, Enrollment
from config.academy_time import academy_localtime, academy_today


_HOURS_MINUTES = re.compile(r"^(\d+)\s*h\s*(\d+)?", re.IGNORECASE)
_COLON = re.compile(r"^(\d+):(\d{1,2})$")
_MINUTES = re.compile(r"^(\d+)\s*(min|mn|m|minutes?)?\.?$", re.IGNORECASE)


def parse_duration_minutes(value: Optional[str]) -> Optional[int]:
    """« 15 min », « 1h30 », « 1 h », « 01:30 », « 20 » -> minutes (None si illisible)."""
    if not value:
        return None
    text = str(value).strip().lower().replace("heures", "h").replace("heure", "h")
    match = _HOURS_MINUTES.match(text)
    if match:
        return int(match.group(1)) * 60 + int(match.group(2) or 0)
    match = _COLON.match(text)
    if match:
        return int(match.group(1)) * 60 + int(match.group(2))
    match = _MINUTES.match(text)
    if match:
        return int(match.group(1))
    return None


def _attempt_times(enrollment: Enrollment) -> List[datetime]:
    """Dates des quiz passés (enregistrées en texte ISO dans l'inscription)."""
    out = []
    for attempt in enrollment.test_attempts or []:
        try:
            stamp = datetime.fromisoformat(attempt.get("attempted_at") or "")
        except (TypeError, ValueError):
            continue
        out.append(stamp if timezone.is_aware(stamp) else timezone.make_aware(stamp))
    return out


def _sum_minutes(durations: Iterable[Optional[str]]) -> int:
    return sum(parse_duration_minutes(d) or 0 for d in durations)


def _completed_count_for_user(user_id: int) -> int:
    total = 0
    for enrollment in Enrollment.objects.filter(user_id=user_id).only("completed_lessons"):
        total += len(enrollment.completed_lessons or [])
    return total


def _total_lessons_for_user(user_id: int) -> int:
    course_ids = list(
        Enrollment.objects.filter(user_id=user_id).values_list("course_id", flat=True)
    )
    if not course_ids:
        return 0
    return CourseLesson.objects.filter(section__course_id__in=course_ids).count()


def _average_progress(user_id: int) -> float:
    """Progression moyenne des cours suivis : la carte « Progression moyenne » et
    l'anneau « Progression globale » lisent ce même chiffre (29c)."""
    progresses = list(
        Enrollment.objects.filter(user_id=user_id).values_list("progress_percentage", flat=True)
    )
    return sum(p or 0 for p in progresses) / len(progresses) if progresses else 0


# --------------------------------------------------------------------------- #
# Stats
# --------------------------------------------------------------------------- #
def get_dashboard_stats(user) -> dict:
    enrolled_count = Enrollment.objects.filter(user_id=user.id).count()
    certificates_count = Certificate.objects.filter(user_id=user.id).count()

    completed = _completed_count_for_user(user.id)
    total = _total_lessons_for_user(user.id)

    average_progress = _average_progress(user.id)

    # Temps d'étude : durées indiquées sur les leçons terminées (pas d'estimation inventée).
    completed_ids = set()
    for enrollment in Enrollment.objects.filter(user_id=user.id).only("completed_lessons"):
        completed_ids.update(enrollment.completed_lessons or [])
    study_minutes = _sum_minutes(
        CourseLesson.objects.filter(id__in=completed_ids).values_list("duration", flat=True)
    )

    return {
        "enrolled_courses_count": enrolled_count,
        "certificates_count": certificates_count,
        "completed_lessons_count": completed,
        "total_lessons_count": total,
        "study_minutes": study_minutes,
        "total_study_hours": round(study_minutes / 60, 1),
        "average_progress": round(average_progress, 1),
    }


# --------------------------------------------------------------------------- #
# Enrolled courses (with progress)
# --------------------------------------------------------------------------- #
def get_enrolled_courses(user) -> List[dict]:
    """Cours suivis, du plus récemment travaillé au plus ancien.

    « Dernière activité » : leçon terminée, quiz commencé ou envoyé, certificat,
    ou à défaut l'inscription. `completed` : cours terminé (100 % ou certificat).
    """
    from apps.enrollments.services import last_activity

    enrollments = Enrollment.objects.filter(user_id=user.id).select_related("course")

    rows = []
    for enrollment in enrollments:
        course = enrollment.course
        if not course:
            continue
        activity = last_activity(enrollment)
        progress = round(enrollment.progress_percentage or 0, 1)
        rows.append((activity, {
            "id": course.id,
            "title": course.title,
            # Même calcul que la fiche cours (leçons et quiz).
            "progress": progress,
            "completed": bool(enrollment.completed_at) or progress >= 100,
            "last_activity_timestamp": activity.isoformat() if activity else None,
            "image_url": course.image_url or None,
        }))
    oldest = timezone.make_aware(datetime(2000, 1, 1))
    rows.sort(key=lambda pair: pair[0] or oldest, reverse=True)
    return [row for _, row in rows]


# --------------------------------------------------------------------------- #
# Overall progress
# --------------------------------------------------------------------------- #
def get_overall_progress(user) -> dict:
    has_courses = Enrollment.objects.filter(user_id=user.id).exists()
    completed_pct = _average_progress(user.id)
    in_progress_pct = (100 - completed_pct) if has_courses else 0
    return {
        "completed_percentage": round(completed_pct, 1),
        "in_progress_percentage": round(in_progress_pct, 1),
    }


# --------------------------------------------------------------------------- #
# Weekly activity
# --------------------------------------------------------------------------- #
def get_weekly_activity(user) -> List[dict]:
    """
    Approximation: we don't track per-lesson completion timestamps, so we use
    enrollment.enrolled_at / completed_at as proxies for activity on that day.
    """
    today = academy_today()
    days_labels = ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"]
    start = today - timedelta(days=6)
    counts = {start + timedelta(days=i): 0 for i in range(7)}

    for enrollment in Enrollment.objects.filter(user_id=user.id):
        stamps = [d for d in (enrollment.enrolled_at, enrollment.completed_at) if d] + _attempt_times(enrollment)
        for stamp in stamps:
            day = academy_localtime(stamp).date()
            if day in counts:
                counts[day] += 1

    return [
        {"day_of_week": days_labels[day.weekday()], "date": day.isoformat(), "activities": count}
        for day, count in counts.items()
    ]


# --------------------------------------------------------------------------- #
# Recommended courses
# --------------------------------------------------------------------------- #
def get_recommended_courses(user) -> List[dict]:
    enrolled_ids = Enrollment.objects.filter(user_id=user.id).values_list(
        "course_id", flat=True
    )
    courses = (
        Course.objects.filter(status=CourseStatus.PUBLISHED)
        .exclude(id__in=list(enrolled_ids))
        .select_related("instructor")
        .prefetch_related("sections__lessons")
        .order_by("-created_at")[:4]
    )
    out = []
    for c in courses:
        durations = [lesson.duration for section in c.sections.all() for lesson in section.lessons.all()]
        minutes = _sum_minutes(durations)
        out.append(
            {
                "id": c.id,
                "title": c.title,
                "category": c.category,
                "instructor_name": getattr(c.instructor, "name", None) or "Formateur",
                "lessons_count": len(durations),
                "duration_minutes": minutes or None,
                "image_url": c.image_url or None,
            }
        )
    return out


# --------------------------------------------------------------------------- #
# Recent certificates
# --------------------------------------------------------------------------- #
def get_recent_certificates(user) -> List[dict]:
    certs = (
        Certificate.objects.filter(user_id=user.id)
        .select_related("course")
        .order_by("-issue_date")[:3]
    )
    return [
        {
            "id": cert.id,
            "course_name": cert.course.title if cert.course else "Cours supprimé",
            "date_obtained": cert.issue_date.strftime("%Y-%m-%d")
            if cert.issue_date
            else None,
        }
        for cert in certs
    ]
