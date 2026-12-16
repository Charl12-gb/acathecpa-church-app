"""
Business rules on a course as a whole: when it may be published or deleted,
and the instructor's view of its students.
"""
from __future__ import annotations

from typing import List, Optional

from django.db.models import Count, FloatField, IntegerField, OuterRef, Subquery, Sum
from django.db.models.functions import Coalesce

from .models import Course, CourseLesson, CourseTest


def has_learning_content(course_id: int) -> bool:
    """True when the course has at least one lesson or one quiz with questions."""
    return (
        CourseLesson.objects.filter(section__course_id=course_id).exists()
        or CourseTest.objects.filter(section__course_id=course_id, questions__isnull=False).exists()
    )


def publish_error(course: Course) -> Optional[str]:
    if not has_learning_content(course.id):
        return "Ajoutez au moins une leçon ou un quiz avant de publier ce cours."
    return None


def delete_error(course: Course) -> Optional[str]:
    """A course that students joined or paid for is kept for their records."""
    from apps.enrollments.models import Certificate, Enrollment
    from apps.payments.models import Payment

    if (
        Enrollment.objects.filter(course_id=course.id).exists()
        or Payment.objects.filter(course_id=course.id).exists()
        or Certificate.objects.filter(course_id=course.id).exists()
    ):
        return (
            "Ce cours a des étudiants inscrits, des paiements ou des certificats : "
            "il ne peut pas être supprimé. Repassez-le en brouillon pour le retirer du catalogue."
        )
    return None


def with_instructor_metrics(qs):
    """Annotate courses with their number of students and completed revenue.

    - ``students_count`` : inscrits au cours (un étudiant compte une fois par cours) ;
    - ``instructor_students_count`` : étudiants DISTINCTS de tous les cours du même
      formateur. C'est le chiffre à afficher quand on parle « d'étudiants » pour
      plusieurs cours : additionner ``students_count`` compterait deux fois un
      étudiant inscrit à deux cours (même chiffre que le tableau de bord).
    """
    from apps.enrollments.models import Enrollment
    from apps.payments.models import Payment, PaymentStatus

    revenue = (
        Payment.objects.filter(course_id=OuterRef("pk"), status=PaymentStatus.COMPLETED)
        .values("course_id")
        .annotate(total=Sum("amount"))
        .values("total")
    )
    distinct_students = (
        Enrollment.objects.filter(course__instructor_id=OuterRef("instructor_id"))
        .order_by()
        .values("course__instructor_id")
        .annotate(total=Count("user_id", distinct=True))
        .values("total")
    )
    return qs.annotate(
        students_count=Count("enrollments", distinct=True),
        instructor_students_count=Coalesce(
            Subquery(distinct_students, output_field=IntegerField()), 0, output_field=IntegerField()
        ),
        revenue=Coalesce(Subquery(revenue, output_field=FloatField()), 0.0, output_field=FloatField()),
    )


def _attempt_details(attempts: list, questions: dict) -> List[dict]:
    """Détail des tentatives d'un quiz pour le formateur, réponses libres comprises."""
    out = []
    for a in attempts:
        out.append({
            "attempt_number": a.get("attempt_number"),
            "score": a.get("score"),
            "passed": bool(a.get("passed")),
            "points_earned": a.get("points_earned"),
            "points_possible": a.get("points_possible"),
            "attempted_at": a.get("attempted_at"),
            "timed_out": bool(a.get("timed_out")),
            "open_answers": [
                {
                    "question_id": item.get("question_id"),
                    "question_text": questions.get(item.get("question_id"), "Question supprimée"),
                    "answer": item.get("answer") or "",
                }
                for item in (a.get("open_answers") or [])
            ],
        })
    return out


def course_students(course: Course) -> List[dict]:
    """One row per enrolled student: progress, quiz results, certificate.

    « Terminé » veut dire 100 % (``is_finished``) ; le certificat est à part
    (``certificate_code`` vide : pas encore demandé).
    """
    from apps.enrollments.models import Certificate, Enrollment
    from apps.enrollments import services as enrollment_services

    tests = list(
        CourseTest.objects.filter(section__course_id=course.id)
        .order_by("section__order")
        .prefetch_related("questions")
    )
    questions = {q.id: q.question_text for t in tests for q in t.questions.all()}
    certificates = {
        c.user_id: c.verification_code
        for c in Certificate.objects.filter(course_id=course.id)
    }
    rows = []
    for e in Enrollment.objects.filter(course_id=course.id).select_related("user").order_by("-enrolled_at"):
        # Quiz minuté abandonné : la tentative compte une fois le temps écoulé.
        enrollment_services.close_expired_quizzes(e)
        attempts = e.test_attempts or []
        quizzes = []
        for test in tests:
            mine = [a for a in attempts if a.get("test_id") == test.id]
            quizzes.append({
                "test_id": test.id,
                "title": test.title,
                "attempts": len(mine),
                "attempts_allowed": enrollment_services.allowed_attempts(e, test),
                "extra_attempts": enrollment_services.extra_attempts_for(e, test.id),
                "best_score": max((a.get("score", 0) for a in mine), default=None),
                "passed": any(a.get("passed") for a in mine),
                "in_progress": str(test.id) in (e.quizzes_in_progress or {}),
                "can_grant_attempt": enrollment_services.can_grant_attempt(e, test),
                "attempt_details": _attempt_details(mine, questions),
            })
        activity = enrollment_services.last_activity(e)
        rows.append({
            "user_id": e.user_id,
            "name": e.user.name or e.user.email.split("@")[0],
            "email": e.user.email,
            "enrolled_at": e.enrolled_at,
            "progress_percentage": e.progress_percentage,
            "completed_lessons": len(e.completed_lessons or []),
            "completed_at": e.completed_at,
            "is_finished": bool(e.completed_at) or (e.progress_percentage or 0) >= 100,
            "last_activity": activity.isoformat() if activity else e.enrolled_at.isoformat(),
            "quizzes": quizzes,
            "certificate_code": certificates.get(e.user_id),
        })
    return rows
