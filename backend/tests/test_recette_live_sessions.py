"""
Sessions en direct (recette du 15/12) : sessions ouvertes à tous, emails
(programmée, déplacée, annulée, reprogrammée), liste de gestion, présence,
durées et messages de la visioconférence.
"""
from __future__ import annotations

import logging
from datetime import timedelta
from smtplib import SMTPException

import pytest
from django.core import mail
from django.core.mail.backends.base import BaseEmailBackend
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.courses.models import Course, CourseStatus
from apps.enrollments.models import Enrollment
from apps.live_sessions.models import LiveSession, LiveSessionAttendance, LiveSessionStatus
from apps.live_sessions.services import EMAIL_BATCH_SIZE
from apps.permissions.models import Role

API = "/api/v1"
CHOOSE_COURSE = "Choisissez une formation, ou « Aucune formation : session ouverte à tous »."
DURATION = "La durée doit être comprise entre 15 et 480 minutes."


class FailingBackend(BaseEmailBackend):
    """Serveur d'envoi en panne."""

    def send_messages(self, email_messages):
        raise SMTPException("serveur injoignable")


@pytest.fixture(autouse=True)
def _emails():
    with override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
                           DEFAULT_FROM_EMAIL="contact@acathecpa.test", FRONTEND_URL="https://acathecpa.test"):
        yield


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
def students(roles):
    return {
        "awa": _user("awa@acathecpa.test", roles["student"], name="Awa Koné"),
        "koffi": _user("koffi@acathecpa.test", roles["student"], name="Koffi Agbodjan"),
        # A refusé les emails de sessions dans son profil.
        "refuse": _user("sena@acathecpa.test", roles["student"], name="Séna Dossou", notify_live_sessions=False),
        # Compte désactivé.
        "inactif": _user("ancien@acathecpa.test", roles["student"], name="Ancien", is_active=False),
    }


def _course(prof, title="Introduction à la missiologie"):
    return Course.objects.create(title=title, instructor=prof, status=CourseStatus.PUBLISHED, is_free=True)


def _later(**delta):
    return (timezone.now() + timedelta(**(delta or {"days": 2}))).isoformat()


def _session(host, course=None, **extra):
    extra.setdefault("scheduled_for", timezone.now() + timedelta(days=2))
    extra.setdefault("title", "Temps de prière")
    return LiveSession.objects.create(host=host, course=course, **extra)


# --------------------------------------------------------------------------- #
# Session sans formation : ouverte à tous
# --------------------------------------------------------------------------- #
def test_a_session_needs_a_course_or_an_explicit_open_choice(prof):
    course = _course(prof)
    client = _client(prof)

    resp = client.post(f"{API}/live-sessions/", {"title": "Sans choix", "scheduled_for": _later()}, format="json")
    assert resp.status_code == 400
    assert resp.data["course_id"] == [CHOOSE_COURSE]

    resp = client.post(f"{API}/live-sessions/", {"title": "Les deux", "scheduled_for": _later(),
                                                "course_id": course.id, "open_to_all": True}, format="json")
    assert resp.status_code == 400
    assert resp.data["course_id"] == [CHOOSE_COURSE]
    assert not LiveSession.objects.exists()


def test_open_session_is_listed_for_every_student_and_emails_them(prof, students):
    resp = _client(prof).post(f"{API}/live-sessions/", {
        "title": "Veillée de prière", "scheduled_for": _later(), "duration_minutes": 90, "open_to_all": True,
    }, format="json")
    assert resp.status_code == 201, resp.data
    assert resp.data["open_to_all"] is True
    assert resp.data["course_id"] is None and resp.data["course_title"] is None
    # Seulement les étudiants actifs qui acceptent ces emails ; jamais les professeurs.
    assert resp.data["notification"] == {"sent": 2, "failed": False}
    [email] = mail.outbox
    assert email.to == ["contact@acathecpa.test"]
    assert email.bcc == ["awa@acathecpa.test", "koffi@acathecpa.test"]
    assert email.subject == "Session en direct : Veillée de prière"
    assert "« Veillée de prière » (ouverte à tous) est programmée le" in email.body
    assert f"https://acathecpa.test/my-live-sessions?session={resp.data['id']}" in email.body

    for student in (students["awa"], students["refuse"]):
        [row] = _client(student).get(f"{API}/live-sessions/").data
        assert row["title"] == "Veillée de prière" and row["open_to_all"] is True


@override_settings(JITSI_APP_ID="vpaas-magic-cookie-1")
def test_anyone_logged_in_can_join_an_open_session(prof, other_prof, students):
    session = _session(prof, open_to_all=True, status=LiveSessionStatus.LIVE)
    for user in (students["awa"], other_prof):
        resp = _client(user).post(f"{API}/live-sessions/{session.id}/join")
        assert resp.status_code == 200, resp.data
        assert _client(user).get(f"{API}/live-sessions/{session.id}").status_code == 200
    assert LiveSessionAttendance.objects.filter(live_session=session).count() == 2
    # Pas sans compte.
    assert APIClient().post(f"{API}/live-sessions/{session.id}/join").status_code == 401


@override_settings(JITSI_APP_ID="vpaas-magic-cookie-1")
def test_a_course_session_stays_reserved_to_its_students(prof, students):
    course = _course(prof)
    Enrollment.objects.create(user=students["awa"], course=course)
    session = _session(prof, course, status=LiveSessionStatus.LIVE)
    # Une session dont la formation a été supprimée ne devient pas publique.
    orphan = _session(prof, None, title="Ancienne session")

    [row] = _client(students["awa"]).get(f"{API}/live-sessions/").data
    assert row["id"] == session.id and row["course_title"] == "Introduction à la missiologie"
    assert _client(students["koffi"]).get(f"{API}/live-sessions/").data == []
    assert _client(students["koffi"]).post(f"{API}/live-sessions/{session.id}/join").status_code == 403
    assert _client(students["koffi"]).get(f"{API}/live-sessions/{orphan.id}").status_code == 404


def test_open_sessions_follow_the_usual_management_rights(prof, other_prof, admin, students):
    session = _session(prof, open_to_all=True)
    # Un étudiant ne programme pas de session, même ouverte à tous.
    resp = _client(students["awa"]).post(f"{API}/live-sessions/", {
        "title": "Moi aussi", "scheduled_for": _later(), "open_to_all": True}, format="json")
    assert resp.status_code == 403

    # Un autre professeur peut la rejoindre, pas la gérer.
    client = _client(other_prof)
    assert client.put(f"{API}/live-sessions/{session.id}", {"title": "Piratée"}, format="json").status_code == 403
    assert client.patch(f"{API}/live-sessions/{session.id}/status", {"status": "live"},
                        format="json").status_code == 403
    assert client.delete(f"{API}/live-sessions/{session.id}").status_code == 403
    assert client.get(f"{API}/live-sessions/{session.id}/attendance").status_code == 403
    session.refresh_from_db()
    assert session.title == "Temps de prière"

    # Son animateur et un admin, oui.
    assert _client(prof).put(f"{API}/live-sessions/{session.id}", {"title": "Prière du soir"},
                             format="json").status_code == 200
    assert _client(admin).delete(f"{API}/live-sessions/{session.id}").status_code == 200


def test_a_rescheduled_open_session_stays_open_to_all(prof, students):
    session = _session(prof, open_to_all=True, status=LiveSessionStatus.ENDED,
                       scheduled_for=timezone.now() - timedelta(days=1))
    resp = _client(prof).post(f"{API}/live-sessions/{session.id}/reschedule", {"scheduled_for": _later()},
                              format="json")
    assert resp.status_code == 201, resp.data
    assert resp.data["open_to_all"] is True
    assert resp.data["notification"] == {"sent": 2, "failed": False}
    assert mail.outbox[-1].subject == "Session en direct reprogrammée : Temps de prière"
    assert "a été reprogrammée le" in mail.outbox[-1].body


# --------------------------------------------------------------------------- #
# Formations proposées dans le formulaire (un admin les voit toutes)
# --------------------------------------------------------------------------- #
def test_course_options_admin_sees_every_course(prof, other_prof, admin, students):
    mine = _course(prof, "Herméneutique")
    theirs = _course(other_prof, "Histoire de l'Église")

    rows = _client(prof).get(f"{API}/live-sessions/courses").data
    assert [r["id"] for r in rows] == [mine.id]

    rows = _client(admin).get(f"{API}/live-sessions/courses").data
    assert {r["id"] for r in rows} == {mine.id, theirs.id}
    assert {r["instructor_name"] for r in rows} == {"Aminata Diallo", "Jean Houngbo"}

    assert _client(students["awa"]).get(f"{API}/live-sessions/courses").status_code == 403

    # L'admin peut programmer pour la formation d'un autre ; un professeur, non.
    when = _later()
    assert _client(admin).post(f"{API}/live-sessions/", {"title": "Q/R", "scheduled_for": when,
                                                         "course_id": theirs.id}, format="json").status_code == 201
    resp = _client(prof).post(f"{API}/live-sessions/", {"title": "Q/R", "scheduled_for": when,
                                                        "course_id": theirs.id}, format="json")
    assert resp.status_code == 403
    assert resp.data["detail"] == "Vous ne pouvez programmer des sessions que pour vos propres formations."


# --------------------------------------------------------------------------- #
# Emails : déplacée, annulée, échec d'envoi
# --------------------------------------------------------------------------- #
@override_settings(ACADEMY_TIME_ZONE="Africa/Porto-Novo")
def test_moving_a_scheduled_session_emails_the_students(prof, students):
    from datetime import datetime, timezone as dt_timezone

    course = _course(prof)
    for key in ("awa", "refuse"):
        Enrollment.objects.create(user=students[key], course=course)
    session = _session(prof, course, scheduled_for=datetime(2030, 12, 15, 17, 0, tzinfo=dt_timezone.utc))
    client = _client(prof)

    # Seul le titre change : pas d'email.
    resp = client.put(f"{API}/live-sessions/{session.id}", {
        "title": "Prière du soir", "scheduled_for": session.scheduled_for.isoformat()}, format="json")
    assert resp.status_code == 200, resp.data
    assert resp.data["notification"] is None
    assert mail.outbox == []

    resp = client.put(f"{API}/live-sessions/{session.id}", {"scheduled_for": "2030-12-16T19:30:00+01:00"},
                      format="json")
    assert resp.status_code == 200, resp.data
    assert resp.data["notification"] == {"sent": 1, "failed": False}
    [email] = mail.outbox
    assert email.bcc == ["awa@acathecpa.test"]
    assert email.subject == "Session en direct déplacée : Prière du soir"
    assert ("de la formation « Introduction à la missiologie » est déplacée : elle aura lieu le "
            "16/12/2030 à 19:30 (heure de Porto-Novo, UTC+1), au lieu du 15/12/2030 à 18:00") in email.body


def test_deleting_an_upcoming_session_emails_a_cancellation(prof, students):
    course = _course(prof)
    Enrollment.objects.create(user=students["awa"], course=course)
    upcoming = _session(prof, course, title="Étude de Marc")
    ended = _session(prof, course, title="Lancement", status=LiveSessionStatus.ENDED,
                     scheduled_for=timezone.now() - timedelta(days=3))
    client = _client(prof)

    resp = client.delete(f"{API}/live-sessions/{upcoming.id}")
    assert resp.status_code == 200
    assert resp.data["notification"] == {"sent": 1, "failed": False}
    [email] = mail.outbox
    assert email.subject == "Session en direct annulée : Étude de Marc"
    assert "« Étude de Marc » de la formation « Introduction à la missiologie », prévue le" in email.body
    assert "est annulée." in email.body
    assert not LiveSession.objects.filter(pk=upcoming.id).exists()

    # Une session passée se supprime sans prévenir personne.
    resp = client.delete(f"{API}/live-sessions/{ended.id}")
    assert resp.status_code == 200 and resp.data["notification"] is None
    assert len(mail.outbox) == 1


def test_the_trainer_is_told_when_the_email_could_not_be_sent(prof, students, caplog):
    session = _session(prof, open_to_all=True)
    with override_settings(EMAIL_BACKEND="tests.test_recette_live_sessions.FailingBackend"), \
            caplog.at_level(logging.ERROR):
        resp = _client(prof).delete(f"{API}/live-sessions/{session.id}")
    # La session est bien supprimée, et l'échec est signalé.
    assert resp.status_code == 200
    assert resp.data["notification"] == {"sent": 0, "failed": True}
    assert not LiveSession.objects.filter(pk=session.id).exists()
    assert "serveur injoignable" in caplog.text


def test_many_students_are_emailed_in_batches(prof, roles):
    for i in range(EMAIL_BATCH_SIZE * 2 + 3):
        _user(f"etudiant{i:03d}@acathecpa.test", roles["student"])
    resp = _client(prof).post(f"{API}/live-sessions/", {
        "title": "Conférence", "scheduled_for": _later(), "open_to_all": True}, format="json")
    assert resp.data["notification"] == {"sent": EMAIL_BATCH_SIZE * 2 + 3, "failed": False}
    assert [len(m.bcc) for m in mail.outbox] == [EMAIL_BATCH_SIZE, EMAIL_BATCH_SIZE, 3]


# --------------------------------------------------------------------------- #
# Liste de gestion : seulement les sessions que l'on gère, paginée
# --------------------------------------------------------------------------- #
def test_the_management_list_only_shows_manageable_sessions(prof, other_prof, admin, roles):
    # Le professeur suit aussi la formation d'un collègue.
    course = _course(other_prof)
    Enrollment.objects.create(user=prof, course=course)
    followed = _session(other_prof, course, title="Session du collègue")
    open_by_other = _session(other_prof, open_to_all=True, title="Ouverte par un collègue")
    mine = _session(prof, open_to_all=True, title="La mienne", status=LiveSessionStatus.LIVE)

    data = _client(prof).get(f"{API}/live-sessions/", {"scope": "manage"}).data
    assert [r["id"] for r in data["results"]] == [mine.id]
    assert data["count"] == 1
    assert data["counts"] == {"all": 1, "scheduled": 0, "live": 1, "ended": 0}

    # Les autres sessions restent dans sa liste de participant.
    rows = _client(prof).get(f"{API}/live-sessions/").data
    assert {r["id"] for r in rows} == {followed.id, open_by_other.id}

    data = _client(admin).get(f"{API}/live-sessions/", {"scope": "manage"}).data
    assert data["count"] == 3


def test_an_admin_participant_list_is_like_everyone_elses(prof, other_prof, admin):
    """Page « Sessions en direct » côté étudiant d'un admin : ses formations et les sessions ouvertes."""
    course_a = _course(prof, "Herméneutique")
    course_b = _course(other_prof, "Histoire de l'Église")
    Enrollment.objects.create(user=admin, course=course_a)
    on_a = _session(prof, course_a, title="Session A")
    _session(other_prof, course_b, title="Session B")
    open_session = _session(other_prof, open_to_all=True, title="Ouverte")

    rows = _client(admin).get(f"{API}/live-sessions/").data
    assert {r["title"] for r in rows} == {"Session A", "Ouverte"}
    assert {r["id"] for r in rows} == {on_a.id, open_session.id}

    # La liste de gestion d'un admin montre toujours toutes les sessions.
    data = _client(admin).get(f"{API}/live-sessions/", {"scope": "manage"}).data
    assert {r["title"] for r in data["results"]} == {"Session A", "Session B", "Ouverte"}


def test_the_management_list_is_paginated_and_filtered(prof):
    start = timezone.now() + timedelta(days=1)
    for i in range(25):
        _session(prof, open_to_all=True, title=f"Session {i}", scheduled_for=start + timedelta(hours=i))
    _session(prof, open_to_all=True, title="Finie", status=LiveSessionStatus.ENDED)
    client = _client(prof)

    first = client.get(f"{API}/live-sessions/", {"scope": "manage", "limit": 20}).data
    second = client.get(f"{API}/live-sessions/", {"scope": "manage", "limit": 20, "skip": 20}).data
    assert first["count"] == 26 and len(first["results"]) == 20 and len(second["results"]) == 6
    assert not {r["id"] for r in first["results"]} & {r["id"] for r in second["results"]}

    ended = client.get(f"{API}/live-sessions/", {"scope": "manage", "status": "ended"}).data
    assert [r["title"] for r in ended["results"]] == ["Finie"] and ended["count"] == 1
    # Des paramètres invalides ne cassent pas la liste.
    assert client.get(f"{API}/live-sessions/", {"scope": "manage", "limit": "abc", "status": "x"}).status_code == 200


# --------------------------------------------------------------------------- #
# Présence : l'animateur n'est pas compté
# --------------------------------------------------------------------------- #
def _attend(session, user):
    now = timezone.now()
    LiveSessionAttendance.objects.create(live_session=session, user=user, first_joined_at=now,
                                         last_joined_at=now, total_duration_seconds=600, join_count=1)


def test_attendance_rate_excludes_the_host_and_never_exceeds_100(prof, admin, students):
    course = _course(prof)
    Enrollment.objects.create(user=students["awa"], course=course)
    session = _session(prof, course, status=LiveSessionStatus.ENDED)
    client = _client(prof)

    # Personne n'est venu : 0 %, pas « — ».
    _attend(session, prof)
    data = client.get(f"{API}/live-sessions/{session.id}/attendance").data
    assert data["unique_attendees"] == 0 and data["attendees"] == []
    assert data["expected_attendees"] == 1 and data["attendance_rate"] == 0

    # L'étudiante et un admin (non inscrit) sont venus : 1 inscrite sur 1 = 100 %.
    _attend(session, students["awa"])
    _attend(session, admin)
    data = client.get(f"{API}/live-sessions/{session.id}/attendance").data
    assert data["unique_attendees"] == 2
    assert data["enrolled_attendees"] == 1
    assert data["attendance_rate"] == 100


def test_an_open_session_has_participants_but_no_rate(prof, students):
    session = _session(prof, open_to_all=True, status=LiveSessionStatus.ENDED)
    _attend(session, prof)
    _attend(session, students["awa"])
    data = _client(prof).get(f"{API}/live-sessions/{session.id}/attendance").data
    assert data["open_to_all"] is True
    assert data["unique_attendees"] == 1
    assert data["expected_attendees"] is None and data["attendance_rate"] is None


# --------------------------------------------------------------------------- #
# Durée : mêmes bornes partout ; message de la visioconférence
# --------------------------------------------------------------------------- #
def test_duration_bounds_are_the_same_everywhere(prof):
    session = _session(prof, open_to_all=True, status=LiveSessionStatus.ENDED,
                       scheduled_for=timezone.now() - timedelta(days=1))
    client = _client(prof)
    for minutes in (10, 481):
        resp = client.post(f"{API}/live-sessions/", {"title": "Courte", "scheduled_for": _later(),
                                                    "open_to_all": True, "duration_minutes": minutes}, format="json")
        assert resp.status_code == 400 and resp.data["duration_minutes"] == [DURATION]
        resp = client.post(f"{API}/live-sessions/{session.id}/reschedule",
                           {"scheduled_for": _later(), "duration_minutes": minutes}, format="json")
        assert resp.status_code == 400 and resp.data["duration_minutes"] == [DURATION]
        resp = client.put(f"{API}/live-sessions/{session.id}", {"duration_minutes": minutes}, format="json")
        assert resp.status_code == 400 and resp.data["duration_minutes"] == [DURATION]
    resp = client.post(f"{API}/live-sessions/{session.id}/reschedule",
                       {"scheduled_for": _later(), "duration_minutes": 480}, format="json")
    assert resp.status_code == 201, resp.data


@override_settings(JITSI_APP_ID="")
def test_unconfigured_video_conference_is_explained_simply(prof, caplog):
    session = _session(prof, open_to_all=True, status=LiveSessionStatus.LIVE)
    with caplog.at_level(logging.ERROR):
        resp = _client(prof).post(f"{API}/live-sessions/{session.id}/join")
    assert resp.status_code == 503
    assert resp.data["detail"] == (
        "La visioconférence n'est pas encore configurée sur la plateforme. Prévenez l'administrateur."
    )
    assert "JITSI_APP_ID" in caplog.text


# --------------------------------------------------------------------------- #
# Relecture de sécurité (16/12)
# --------------------------------------------------------------------------- #
def _rsa_pair():
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption()).decode()
    return pem, key.public_key()


ROOM_RE = r"^live-session-[0-9a-f]{32}$"


def test_animateur_choisit_salle_joker(prof, students):
    """I6 : l'animateur ne choisit jamais la salle ; le jeton ne vaut que pour la salle exacte."""
    import re

    import jwt

    pem, public_key = _rsa_pair()
    other = _session(prof, open_to_all=True, title="Autre session")
    other_room = other.meeting_room_name = "live-session-" + "f" * 32
    other.save()
    client = _client(prof)

    # Une salle « * » (toutes les salles du compte) ou celle d'une autre session est ignorée.
    for wanted in ("*", other_room, f"live-session-{other.id}"):
        resp = client.post(f"{API}/live-sessions/", {"title": "T", "scheduled_for": _later(), "open_to_all": True,
                                                    "meeting_room_name": wanted}, format="json")
        assert resp.status_code == 201, resp.data
        assert "meeting_room_name" not in resp.data
        room = LiveSession.objects.get(pk=resp.data["id"]).meeting_room_name
        assert re.fullmatch(ROOM_RE, room) and room != other_room
    session = LiveSession.objects.get(pk=resp.data["id"])
    resp = client.put(f"{API}/live-sessions/{session.id}", {"title": "T2", "meeting_room_name": "*"}, format="json")
    assert resp.status_code == 200
    session.refresh_from_db()
    assert re.fullmatch(ROOM_RE, session.meeting_room_name)

    with override_settings(JITSI_APP_ID="vpaas-magic-cookie-1", JITSI_KID="vpaas-magic-cookie-1/abc",
                           JITSI_PRIVATE_KEY=pem):
        join = client.post(f"{API}/live-sessions/{session.id}/join").data
    claims = jwt.decode(join["jwt"], public_key, algorithms=["RS256"], audience="jitsi")
    assert join["room"] == claims["room"] == session.meeting_room_name
    assert claims["context"]["user"]["moderator"] == "true"


def test_an_old_room_name_is_replaced_when_joining(prof, students):
    import re

    import jwt

    from apps.live_sessions import jitsi

    pem, public_key = _rsa_pair()
    legacy = _session(prof, open_to_all=True, status=LiveSessionStatus.LIVE, meeting_room_name="*")
    old_format = _session(prof, open_to_all=True, status=LiveSessionStatus.LIVE, title="Ancienne",
                          meeting_room_name="live-session-course_4-0123456789ab")
    without = _session(prof, open_to_all=True, status=LiveSessionStatus.LIVE, title="Sans salle")
    with override_settings(JITSI_APP_ID="vpaas-magic-cookie-1", JITSI_KID="vpaas-magic-cookie-1/abc",
                           JITSI_PRIVATE_KEY=pem):
        for session in (legacy, old_format, without):
            join = _client(students["awa"]).post(f"{API}/live-sessions/{session.id}/join").data
            session.refresh_from_db()
            assert re.fullmatch(ROOM_RE, session.meeting_room_name)
            claims = jwt.decode(join["jwt"], public_key, algorithms=["RS256"], audience="jitsi")
            assert join["room"] == claims["room"] == session.meeting_room_name
            assert claims["context"]["user"]["moderator"] == "false"
            # Le même nom pour le participant suivant.
            again = _client(prof).post(f"{API}/live-sessions/{session.id}/join").data
            assert again["room"] == session.meeting_room_name
        # Défense en profondeur : aucun jeton pour un autre nom.
        with pytest.raises(ValueError):
            jitsi.token_for(prof, "*", moderator=True)


def test_a_moved_email_is_not_repeated_within_ten_minutes(prof, students):
    course = _course(prof)
    Enrollment.objects.create(user=students["awa"], course=course)
    session = _session(prof, course)
    client = _client(prof)

    resp = client.put(f"{API}/live-sessions/{session.id}", {"scheduled_for": _later(days=3)}, format="json")
    assert resp.data["notification"] == {"sent": 1, "failed": False}
    # Deuxième changement 2 minutes plus tard : enregistré, sans nouvel email.
    new_date = timezone.now() + timedelta(days=4)
    resp = client.put(f"{API}/live-sessions/{session.id}", {"scheduled_for": new_date.isoformat()}, format="json")
    assert resp.status_code == 200
    assert resp.data["notification"] == {"sent": 0, "failed": False, "throttled": True}
    session.refresh_from_db()
    assert abs((session.scheduled_for - new_date).total_seconds()) < 1
    assert len(mail.outbox) == 1

    # 10 minutes plus tard, un nouveau changement prévient à nouveau.
    LiveSession.objects.filter(pk=session.pk).update(moved_notified_at=timezone.now() - timedelta(minutes=11))
    resp = client.put(f"{API}/live-sessions/{session.id}", {"scheduled_for": _later(days=5)}, format="json")
    assert resp.data["notification"] == {"sent": 1, "failed": False}
    assert len(mail.outbox) == 2


def test_a_failed_moved_email_does_not_block_the_next_one(prof, students):
    course = _course(prof)
    Enrollment.objects.create(user=students["awa"], course=course)
    session = _session(prof, course)
    client = _client(prof)
    with override_settings(EMAIL_BACKEND="tests.test_recette_live_sessions.FailingBackend"):
        resp = client.put(f"{API}/live-sessions/{session.id}", {"scheduled_for": _later(days=3)}, format="json")
    assert resp.data["notification"] == {"sent": 0, "failed": True}
    resp = client.put(f"{API}/live-sessions/{session.id}", {"scheduled_for": _later(days=4)}, format="json")
    assert resp.data["notification"] == {"sent": 1, "failed": False}


def test_a_professor_creates_at_most_five_open_sessions_per_hour(prof, admin, students):
    client = _client(prof)
    payload = {"title": "Prière", "scheduled_for": _later(), "open_to_all": True}
    for _ in range(5):
        assert client.post(f"{API}/live-sessions/", payload, format="json").status_code == 201
    resp = client.post(f"{API}/live-sessions/", payload, format="json")
    assert resp.status_code == 429
    assert resp.data["detail"] == ("Vous avez déjà programmé 5 sessions ouvertes à tous au cours de la "
                                   "dernière heure. Réessayez un peu plus tard.")
    assert LiveSession.objects.filter(host=prof, open_to_all=True).count() == 5

    # Reprogrammer une session ouverte en crée une nouvelle : même limite.
    ended = LiveSession.objects.filter(host=prof).first()
    LiveSession.objects.filter(pk=ended.pk).update(status=LiveSessionStatus.ENDED)
    resp = client.post(f"{API}/live-sessions/{ended.id}/reschedule", {"scheduled_for": _later()}, format="json")
    assert resp.status_code == 429

    # Une session d'une formation reste possible.
    course = _course(prof)
    assert client.post(f"{API}/live-sessions/", {**payload, "open_to_all": False, "course_id": course.id},
                       format="json").status_code == 201
    # Une heure plus tard, c'est à nouveau possible.
    LiveSession.objects.filter(host=prof).update(created_at=timezone.now() - timedelta(hours=1, minutes=1))
    assert client.post(f"{API}/live-sessions/", payload, format="json").status_code == 201

    # Les admins ne sont pas limités.
    for _ in range(6):
        assert _client(admin).post(f"{API}/live-sessions/", payload, format="json").status_code == 201
