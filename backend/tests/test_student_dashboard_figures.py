"""Tableau de bord étudiant : chiffres réels (pas d'heures ni de durées inventées)."""
from __future__ import annotations

import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.courses.models import Course, CourseLesson, CourseSection, CourseStatus
from apps.enrollments.models import Enrollment
from apps.permissions.models import Role
from apps.student_dashboard.services import parse_duration_minutes

API = "/api/v1"


@pytest.mark.parametrize("text, minutes", [
    ("15 min", 15), ("15min", 15), ("1h30", 90), ("1 h 30", 90), ("2h", 120),
    ("01:30", 90), ("20", 20), ("1 heure", 60), ("", None), ("bientôt", None), (None, None),
])
def test_durations_are_read(text, minutes):
    assert parse_duration_minutes(text) == minutes


@pytest.fixture
def setup(db):
    call_command("seed_permissions", verbosity=0)
    roles = {r.name: r for r in Role.objects.all()}
    prof = User.objects.create_user(email="prof@acathecpa.test", password="Password123!", name="Prof", role=roles["professor"])
    student = User.objects.create_user(email="awa@acathecpa.test", password="Password123!", name="Awa", role=roles["student"])
    course = Course.objects.create(title="Doctrine", instructor=prof, status=CourseStatus.PUBLISHED)
    section = CourseSection.objects.create(course=course, title="S1", order=1)
    l1 = CourseLesson.objects.create(section=section, title="L1", type="text", order=1, duration="20 min")
    CourseLesson.objects.create(section=section, title="L2", type="text", order=2, duration="1h")
    other = Course.objects.create(title="Homilétique", instructor=prof, status=CourseStatus.PUBLISHED)
    s2 = CourseSection.objects.create(course=other, title="S1", order=1)
    CourseLesson.objects.create(section=s2, title="A", type="text", order=1, duration="45 min")
    CourseLesson.objects.create(section=s2, title="B", type="text", order=2)
    Enrollment.objects.create(user=student, course=course, completed_lessons=[l1.id], progress_percentage=50.0)
    client = APIClient()
    client.force_authenticate(student)
    return client


def test_stats_use_lesson_durations(setup):
    data = setup.get(f"{API}/student/dashboard/stats").data
    assert data["completed_lessons_count"] == 1
    assert data["total_lessons_count"] == 2
    assert data["study_minutes"] == 20
    assert data["average_progress"] == 50.0


def test_recommended_courses_give_real_length(setup):
    rows = setup.get(f"{API}/student/dashboard/recommended-courses").data
    assert rows[0]["title"] == "Homilétique"
    assert rows[0]["lessons_count"] == 2
    assert rows[0]["duration_minutes"] == 45


def test_weekly_activity_counts_today(setup):
    rows = setup.get(f"{API}/student/dashboard/weekly-activity").data
    assert len(rows) == 7
    assert rows[-1]["activities"] == 1  # l'inscription du jour
    assert rows[-1]["day_of_week"] in {"Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"}
