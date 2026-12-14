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
