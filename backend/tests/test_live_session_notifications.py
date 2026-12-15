"""Emails des sessions en direct : seulement aux étudiants qui les veulent (23a)."""
from __future__ import annotations

from datetime import timedelta

import pytest
from django.core import mail
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone

from apps.accounts.models import User
from apps.courses.models import Course, CourseStatus
from apps.enrollments.models import Enrollment
from apps.live_sessions.models import LiveSession
from apps.live_sessions.services import notify_enrolled_students
from apps.permissions.models import Role


@pytest.fixture
def roles(db):
    call_command("seed_permissions", verbosity=0)
    return {r.name: r for r in Role.objects.all()}


@override_settings(EMAIL_ENABLED=True, EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
def test_only_students_who_want_live_session_emails_get_them(roles):
    prof = User.objects.create_user(email="prof@acathecpa.test", password="Password123!", name="Prof", role=roles["professor"])
    course = Course.objects.create(title="Doctrine", instructor=prof, status=CourseStatus.PUBLISHED)
    wants = User.objects.create_user(email="oui@acathecpa.test", password="Password123!", name="Oui", role=roles["student"])
    refuses = User.objects.create_user(email="non@acathecpa.test", password="Password123!", name="Non",
                                       role=roles["student"], notify_live_sessions=False)
    for student in (wants, refuses):
        Enrollment.objects.create(user=student, course=course)
    session = LiveSession.objects.create(course=course, title="Prière", host=prof,
                                         scheduled_for=timezone.now() + timedelta(days=1))

    assert notify_enrolled_students(session, rescheduled=False) == 1
    assert mail.outbox[-1].bcc == ["oui@acathecpa.test"]


def test_heure_de_l_academie_avec_son_fuseau_dans_l_email():
    """19g : l'heure des emails est celle de l'académie (Bénin) et le fuseau est écrit."""
    from datetime import datetime, timezone as dt_timezone

    from config.academy_time import format_academy_datetime

    dix_huit_heures_utc = datetime(2026, 12, 16, 18, 0, tzinfo=dt_timezone.utc)
    with override_settings(ACADEMY_TIME_ZONE="Africa/Porto-Novo"):
        assert format_academy_datetime(dix_huit_heures_utc) == "16/12/2026 à 19:00 (heure de Porto-Novo, UTC+1)"
    with override_settings(ACADEMY_TIME_ZONE="UTC"):
        assert format_academy_datetime(dix_huit_heures_utc) == "16/12/2026 à 18:00 (UTC)"
    with override_settings(ACADEMY_TIME_ZONE="Pas/UnFuseau"):  # faute de frappe : pas de plantage
        assert format_academy_datetime(dix_huit_heures_utc).startswith("16/12/2026 à 19:00")


@override_settings(EMAIL_ENABLED=True, EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
                   ACADEMY_TIME_ZONE="Africa/Porto-Novo")
def test_l_email_annonce_l_heure_saisie_par_le_formateur(roles):
    """Saisie 20:30 à Porto-Novo (19:30 UTC) : l'email annonce 20:30, pas 19:30."""
    from datetime import datetime, timezone as dt_timezone

    prof = User.objects.create_user(email="prof@acathecpa.test", password="Password123!", name="Prof", role=roles["professor"])
    course = Course.objects.create(title="Doctrine", instructor=prof, status=CourseStatus.PUBLISHED)
    student = User.objects.create_user(email="oui@acathecpa.test", password="Password123!", name="Oui", role=roles["student"])
    Enrollment.objects.create(user=student, course=course)
    session = LiveSession.objects.create(course=course, title="Prière", host=prof,
                                         scheduled_for=datetime(2030, 12, 15, 19, 30, tzinfo=dt_timezone.utc))

    assert notify_enrolled_students(session, rescheduled=False) == 1
    assert "le 15/12/2030 à 20:30 (heure de Porto-Novo, UTC+1)" in mail.outbox[-1].body
