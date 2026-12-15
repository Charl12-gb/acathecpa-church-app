"""29c : une seule progression, à jour, sur toutes les pages de l'étudiant."""
import pytest
from django.utils import timezone

from apps.courses.models import CourseLesson, CourseTest, LessonType, TestQuestion
from apps.enrollments.models import Enrollment
from apps.enrollments.services import enroll_student_in_course, mark_lesson_completed
from apps.student_dashboard import services as dashboard

pytestmark = pytest.mark.django_db


def _progress(user, course):
    return Enrollment.objects.get(user=user, course=course).progress_percentage


def test_ajouter_une_lecon_recalcule_la_progression(student_user, course_with_lessons):
    course, section = course_with_lessons["course"], course_with_lessons["section"]
    enroll_student_in_course(course.id, student_user.id)
    mark_lesson_completed(student_user.id, course.id, course_with_lessons["lessons"][0].id)
    assert _progress(student_user, course) == 50.0

    # Le professeur ajoute une leçon : 1 sur 3, partout (tableau de bord compris).
    nouvelle = CourseLesson.objects.create(section=section, title="L3", type=LessonType.TEXT, order=3)
    assert _progress(student_user, course) == 33.3
    assert dashboard.get_enrolled_courses(student_user)[0]["progress"] == 33.3

    # Puis la retire : retour à 1 sur 2.
    nouvelle.delete()
    assert _progress(student_user, course) == 50.0


def test_un_quiz_compte_des_sa_premiere_question(student_user, course_with_lessons):
    course, section = course_with_lessons["course"], course_with_lessons["section"]
    enroll_student_in_course(course.id, student_user.id)
    mark_lesson_completed(student_user.id, course.id, course_with_lessons["lessons"][0].id)

    quiz = CourseTest.objects.create(section=section, title="Quiz")
    assert _progress(student_user, course) == 50.0  # quiz vide : ne compte pas
    question = TestQuestion.objects.create(test=quiz, question_text="?", points=1)
    assert _progress(student_user, course) == 33.3  # 1 leçon sur 2 leçons + 1 quiz
    question.delete()
    assert _progress(student_user, course) == 50.0


def test_un_cours_termine_reste_a_100(student_user, course_with_lessons):
    course, section = course_with_lessons["course"], course_with_lessons["section"]
    enroll_student_in_course(course.id, student_user.id)
    Enrollment.objects.filter(user=student_user, course=course).update(
        progress_percentage=100.0, completed_at=timezone.now()
    )
    CourseLesson.objects.create(section=section, title="Bonus", type=LessonType.TEXT, order=3)
    assert _progress(student_user, course) == 100.0


def test_progression_moyenne_et_globale_identiques(student_user, course_with_lessons, paid_published_course):
    course = course_with_lessons["course"]
    enroll_student_in_course(course.id, student_user.id)
    mark_lesson_completed(student_user.id, course.id, course_with_lessons["lessons"][0].id)
    Enrollment.objects.create(user=student_user, course=paid_published_course, progress_percentage=0)

    moyenne = dashboard.get_dashboard_stats(student_user)["average_progress"]
    globale = dashboard.get_overall_progress(student_user)
    assert moyenne == globale["completed_percentage"] == 25.0
    assert globale["in_progress_percentage"] == 75.0


def test_ouvrir_un_cours_termine_ne_baisse_pas_sa_progression(student_user, course_with_lessons):
    """La fiche du cours recalcule la progression à l'ouverture : un cours terminé reste à 100 %."""
    from rest_framework.test import APIClient

    course, section = course_with_lessons["course"], course_with_lessons["section"]
    enroll_student_in_course(course.id, student_user.id)
    Enrollment.objects.filter(user=student_user, course=course).update(
        progress_percentage=100.0, completed_at=timezone.now()
    )
    CourseLesson.objects.create(section=section, title="Bonus", type=LessonType.TEXT, order=3)

    client = APIClient()
    client.force_authenticate(student_user)
    resp = client.get(f"/api/v1/courses/{course.id}/me/progress")
    assert resp.status_code == 200
    assert resp.data["progress_percentage"] == 100.0
    assert _progress(student_user, course) == 100.0
