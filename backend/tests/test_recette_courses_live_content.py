"""
QA (recette) rules on the course editor, live sessions and contents:
prices, video links, past dates, premium prices and French messages.
"""
from __future__ import annotations

from datetime import timedelta

import pytest
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.content.models import Content
from apps.courses.models import Course, CourseLesson, CourseSection, CourseStatus, LessonType
from apps.enrollments.models import Enrollment
from apps.live_sessions.models import LiveSession, LiveSessionStatus
from apps.permissions.models import Role

API = "/api/v1"


@pytest.fixture
def roles(db):
    call_command("seed_permissions", verbosity=0)
    return {r.name: r for r in Role.objects.all()}


def _user(email, role, **extra):
    user = User(email=email, name=extra.pop("name", email.split("@")[0].title()), role=role, **extra)
    user.set_password("Password123!")
    user.save()
    return user


def _client(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


@pytest.fixture
def prof(roles):
    return _user("prof@acathecpa.test", roles["professor"], name="Aminata Diallo")


@pytest.fixture
def other_prof(roles):
    return _user("autre.prof@acathecpa.test", roles["professor"], name="Jean Houngbo")


@pytest.fixture
def admin(roles):
    return _user("admin@acathecpa.test", roles["admin"], name="Admin")


@pytest.fixture
def student(roles):
    return _user("eleve@acathecpa.test", roles["student"], name="Awa Koné", email_verified=True)


def _course(prof, **extra):
    extra.setdefault("is_free", True)
    return Course.objects.create(title="Introduction à l'Ancien Testament", instructor=prof, **extra)


# --------------------------------------------------------------------------- #
# Course price (18a)
# --------------------------------------------------------------------------- #
def test_negative_price_is_refused(prof):
    resp = _client(prof).post(f"{API}/courses/", {
        "title": "Les Psaumes", "is_free": False, "price": -500,
    }, format="json")
    assert resp.status_code == 400
    assert "négatif" in str(resp.data["price"])


def test_paid_course_needs_a_price(prof):
    client = _client(prof)
    for price in (0, None):
        resp = client.post(f"{API}/courses/", {"title": "Les Psaumes", "is_free": False, "price": price}, format="json")
        assert resp.status_code == 400, price
        assert "supérieur à 0" in str(resp.data["price"])

    resp = client.post(f"{API}/courses/", {"title": "Les Psaumes", "is_free": False, "price": 5000}, format="json")
    assert resp.status_code == 201, resp.data
    assert resp.data["price"] == 5000


def test_free_course_price_is_zero(prof):
    resp = _client(prof).post(f"{API}/courses/", {"title": "Les Psaumes", "is_free": True, "price": 2500}, format="json")
    assert resp.status_code == 201, resp.data
    assert Course.objects.get(pk=resp.data["id"]).price == 0


def test_status_only_update_keeps_working(prof):
    """The course list switches a course back to draft with only its status."""
    course = _course(prof, status=CourseStatus.PUBLISHED)
    resp = _client(prof).put(f"{API}/courses/{course.id}", {"status": "draft"}, format="json")
    assert resp.status_code == 200, resp.data
    course.refresh_from_db()
    assert course.status == CourseStatus.DRAFT


def test_price_update_is_checked(prof):
    course = _course(prof, is_free=False, price=5000)
    resp = _client(prof).put(f"{API}/courses/{course.id}", {"title": course.title, "price": -1}, format="json")
    assert resp.status_code == 400
    course.refresh_from_db()
    assert course.price == 5000


# --------------------------------------------------------------------------- #
# Course ownership message (20c)
# --------------------------------------------------------------------------- #
def test_another_professor_gets_a_french_refusal(prof, other_prof, admin):
    course = _course(prof)
    resp = _client(other_prof).put(f"{API}/courses/{course.id}", {"title": "Piraté"}, format="json")
    assert resp.status_code == 403
    assert "autorisé à modifier ce cours" in resp.data["detail"]
    assert "Not authorized" not in resp.data["detail"]
    # Admins may still edit any course.
    assert _client(admin).put(f"{API}/courses/{course.id}", {"title": "Corrigé"}, format="json").status_code == 200


# --------------------------------------------------------------------------- #
# Video links (18b)
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("url", [
    "https://www.youtube.com/watch?v=Qm7lKsWbPDk",
    "https://youtu.be/Qm7lKsWbPDk",
    "https://www.youtube.com/embed/Qm7lKsWbPDk",
    "https://vimeo.com/76979871",
    "https://player.vimeo.com/video/76979871",
    "http://testserver/media/uploads/video/intro-abc.mp4",
])
def test_accepted_video_links(prof, url):
    section = CourseSection.objects.create(course=_course(prof), title="S", order=1)
    resp = _client(prof).post(f"{API}/courses/sections/{section.id}/lessons/", {
        "title": "Vidéo", "type": "video", "video_url": url,
    }, format="json")
    assert resp.status_code == 201, resp.data
    assert resp.data["video_url"] == url


@pytest.mark.parametrize("url", [
    "pas-une-url",
    "/dashboard",
    "javascript:alert(1)",
    "ftp://youtube.com/watch?v=abc",
    "https://www.youtube.com/",
    "https://exemple.com/video.mp4",
    "https://vimeo.com/channels",
])
def test_refused_video_links(prof, url):
    section = CourseSection.objects.create(course=_course(prof), title="S", order=1)
    resp = _client(prof).post(f"{API}/courses/sections/{section.id}/lessons/", {
        "title": "Vidéo", "type": "video", "video_url": url,
    }, format="json")
    assert resp.status_code == 400, url
    assert "video_url" in resp.data
    assert not CourseLesson.objects.filter(section=section).exists()


def test_video_link_checked_on_lesson_update_and_section(prof):
    course = _course(prof)
    section = CourseSection.objects.create(course=course, title="S", order=1)
    lesson = CourseLesson.objects.create(section=section, title="L", type=LessonType.VIDEO)
    client = _client(prof)
    resp = client.put(f"{API}/courses/lessons/{lesson.id}", {
        "title": "L", "type": "video", "video_url": "pas-une-url",
    }, format="json")
    assert resp.status_code == 400

    resp = client.put(f"{API}/courses/sections/{section.id}", {
        "title": "S", "order": 1, "content_type": "video", "video_url": "pas-une-url",
    }, format="json")
    assert resp.status_code == 400
    assert "video_url" in resp.data


def test_uploaded_video_path_becomes_absolute(prof):
    section = CourseSection.objects.create(course=_course(prof), title="S", order=1)
    resp = _client(prof).post(f"{API}/courses/sections/{section.id}/lessons/", {
        "title": "Vidéo", "type": "video", "video_url": "/media/uploads/video/intro.mp4",
    }, format="json")
    assert resp.status_code == 201, resp.data
    assert resp.data["video_url"] == "http://testserver/media/uploads/video/intro.mp4"


def test_empty_video_link_is_allowed(prof):
    section = CourseSection.objects.create(course=_course(prof), title="S", order=1)
    resp = _client(prof).post(f"{API}/courses/sections/{section.id}/lessons/", {
        "title": "À venir", "type": "video", "video_url": "",
    }, format="json")
    assert resp.status_code == 201, resp.data
    assert resp.data["video_url"] is None


# --------------------------------------------------------------------------- #
# Live sessions: past dates (19a) and Jitsi message (19e)
# --------------------------------------------------------------------------- #
def test_a_scheduled_session_cannot_be_in_the_past(prof):
    course = _course(prof)
    client = _client(prof)
    past = (timezone.now() - timedelta(days=13)).isoformat()
    resp = client.post(f"{API}/live-sessions/", {"title": "Prière du soir", "scheduled_for": past,
                                                "course_id": course.id}, format="json")
    assert resp.status_code == 400
    assert "déjà passées" in str(resp.data["scheduled_for"])
    assert not LiveSession.objects.exists()

    # « Now » (an instant meeting) is still accepted despite the network delay.
    now = (timezone.now() - timedelta(minutes=1)).isoformat()
    resp = client.post(f"{API}/live-sessions/", {"title": "Direct", "scheduled_for": now,
                                                "course_id": course.id}, format="json")
    assert resp.status_code == 201, resp.data


def test_the_offset_of_the_browser_is_kept(prof):
    """16:03 in Paris (UTC+1 in December) is stored as 15:03 UTC, not 16:03 UTC."""
    course = _course(prof)
    resp = _client(prof).post(f"{API}/live-sessions/", {
        "title": "Étude biblique", "scheduled_for": "2030-12-01T16:03:00+01:00", "course_id": course.id,
    }, format="json")
    assert resp.status_code == 201, resp.data
    assert resp.data["scheduled_for"] == "2030-12-01T15:03:00Z"


def test_rescheduling_or_moving_to_the_past_is_refused(prof):
    course = _course(prof)
    session = LiveSession.objects.create(course=course, host=prof, title="Direct",
                                         scheduled_for=timezone.now() + timedelta(days=1))
    client = _client(prof)
    past = (timezone.now() - timedelta(days=1)).isoformat()
    assert client.post(f"{API}/live-sessions/{session.id}/reschedule", {"scheduled_for": past},
                       format="json").status_code == 400
    assert client.put(f"{API}/live-sessions/{session.id}", {"scheduled_for": past},
                      format="json").status_code == 400
    # Editing only the title of a session keeps its (unchanged) date.
    session.scheduled_for = timezone.now() - timedelta(hours=2)
    session.save()
    resp = client.put(f"{API}/live-sessions/{session.id}", {
        "title": "Nouveau titre", "scheduled_for": session.scheduled_for.isoformat(),
    }, format="json")
    assert resp.status_code == 200, resp.data


def test_students_never_see_the_jitsi_configuration(prof, student, settings):
    settings.JITSI_APP_ID = ""
    course = _course(prof, status=CourseStatus.PUBLISHED)
    Enrollment.objects.create(user=student, course=course)
    session = LiveSession.objects.create(course=course, host=prof, title="Direct", status=LiveSessionStatus.LIVE,
                                         scheduled_for=timezone.now())

    resp = _client(student).post(f"{API}/live-sessions/{session.id}/join")
    assert resp.status_code == 503
    assert resp.data["detail"] == "Session indisponible pour le moment, contactez le formateur."
    assert "JITSI" not in resp.data["detail"]

    # The trainer gets a plain message too: the technical detail goes to the server logs.
    resp = _client(prof).post(f"{API}/live-sessions/{session.id}/join")
    assert resp.status_code == 503
    assert resp.data["detail"] == (
        "La visioconférence n'est pas encore configurée sur la plateforme. Prévenez l'administrateur."
    )


def test_students_only_see_the_public_profile_of_the_host(prof, student):
    course = _course(prof, status=CourseStatus.PUBLISHED)
    Enrollment.objects.create(user=student, course=course)
    LiveSession.objects.create(course=course, host=prof, title="Direct", scheduled_for=timezone.now())
    [row] = _client(student).get(f"{API}/live-sessions/").data
    assert row["host"]["name"] == "Aminata Diallo"
    assert "email" not in row["host"]


@override_settings(JITSI_APP_ID="vpaas-magic-cookie-1")
def test_the_host_can_join_the_session_he_started(prof):
    course = _course(prof)
    session = LiveSession.objects.create(course=course, host=prof, title="Direct", scheduled_for=timezone.now())
    client = _client(prof)
    assert client.patch(f"{API}/live-sessions/{session.id}/status", {"status": "live"},
                        format="json").status_code == 200
    resp = client.post(f"{API}/live-sessions/{session.id}/join")
    assert resp.status_code == 200, resp.data
    assert resp.data["url"].startswith("https://")


# --------------------------------------------------------------------------- #
# Premium contents (20e) and French refusals
# --------------------------------------------------------------------------- #
def test_premium_content_needs_a_price(prof):
    client = _client(prof)
    for price in (0, None):
        resp = client.post(f"{API}/contents/", {
            "title": "Prier avec les Psaumes", "type": "article", "is_premium": True, "price": price,
            "status": "published",
        }, format="json")
        assert resp.status_code == 400, price
        assert "supérieur à 0" in str(resp.data["price"])
    assert not Content.objects.exists()

    resp = client.post(f"{API}/contents/", {
        "title": "Prier avec les Psaumes", "type": "article", "is_premium": True, "price": 1500,
    }, format="json")
    assert resp.status_code == 201, resp.data


def test_negative_content_price_is_refused(prof):
    resp = _client(prof).post(f"{API}/contents/", {
        "title": "Prier", "type": "article", "is_premium": True, "price": -10,
    }, format="json")
    assert resp.status_code == 400
    assert "négatif" in str(resp.data["price"])


def test_switching_premium_off_clears_the_price(prof):
    content = Content.objects.create(title="Prier", type="article", author=prof, is_premium=True, price=1500)
    resp = _client(prof).patch(f"{API}/contents/{content.id}", {"is_premium": False, "price": 1500}, format="json")
    assert resp.status_code == 200, resp.data
    content.refresh_from_db()
    assert content.price is None


def test_editing_someone_elses_content_is_refused_in_french(prof, other_prof):
    content = Content.objects.create(title="Prier", type="article", author=prof)
    resp = _client(other_prof).patch(f"{API}/contents/{content.id}", {"title": "X"}, format="json")
    assert resp.status_code == 403
    assert "autorisé à modifier ce contenu" in resp.data["detail"]


def test_students_cannot_create_content(student):
    resp = _client(student).post(f"{API}/contents/", {"title": "X", "type": "article"}, format="json")
    assert resp.status_code == 403
    assert resp.data["detail"]


# --------------------------------------------------------------------------- #
# Titles without HTML (12m)
# --------------------------------------------------------------------------- #
TITLE_HTML = "Le titre ne peut pas contenir les caractères < ou >."


@pytest.mark.parametrize("title", ["<script>alert(1)</script>", "Genèse > Exode", "<b>Psaumes"])
def test_course_title_cannot_contain_html(prof, title):
    client = _client(prof)
    resp = client.post(f"{API}/courses/", {"title": title, "is_free": True}, format="json")
    assert resp.status_code == 400
    assert resp.data["title"] == [TITLE_HTML]

    course = _course(prof)
    resp = client.put(f"{API}/courses/{course.id}", {"title": title}, format="json")
    assert resp.status_code == 400
    assert resp.data["title"] == [TITLE_HTML]
    course.refresh_from_db()
    assert "<" not in course.title and ">" not in course.title


def test_section_lesson_and_quiz_titles_cannot_contain_html(prof):
    course = _course(prof)
    client = _client(prof)
    resp = client.post(f"{API}/courses/{course.id}/sections/", {"title": "<i>Intro</i>", "order": 0}, format="json")
    assert resp.status_code == 400 and resp.data["title"] == [TITLE_HTML]

    section = CourseSection.objects.create(course=course, title="Intro", order=0)
    resp = client.post(f"{API}/courses/sections/{section.id}/lessons/", {"title": "<img src=x>", "type": "text"},
                       format="json")
    assert resp.status_code == 400 and resp.data["title"] == [TITLE_HTML]

    resp = client.post(f"{API}/courses/sections/{section.id}/tests/", {"title": "Quiz <1>"}, format="json")
    assert resp.status_code == 400 and resp.data["title"] == [TITLE_HTML]

    # Ordinary punctuation stays allowed.
    resp = client.post(f"{API}/courses/", {"title": "Romains 8 : « rien ne nous séparera » (étude) !",
                                          "is_free": True}, format="json")
    assert resp.status_code == 201, resp.data
