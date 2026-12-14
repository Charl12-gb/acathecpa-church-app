"""
Certificats : PDF généré par le serveur (titulaire ou admin seulement), champs
d'affichage (nom, lien de vérification, signataire) et vérification publique.
"""
from __future__ import annotations

import pytest
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.courses.models import Course, CourseStatus
from apps.enrollments.certificate_pdf import french_date, render_certificate_pdf
from apps.audit.models import AuditLog
from apps.enrollments.models import Certificate, CertificateSettings
from apps.permissions.models import Role

API = "/api/v1"


@pytest.fixture
def roles(db):
    call_command("seed_permissions", verbosity=0)
    return {r.name: r for r in Role.objects.all()}


def _user(email, role, name="Awa Koné"):
    user = User(email=email, name=name, role=role, email_verified=True)
    user.set_password("Password123!")
    user.save()
    return user


def _client(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


@pytest.fixture
def certificate(roles):
    prof = _user("prof@acathecpa.test", roles["professor"])
    course = Course.objects.create(title="Homilétique", instructor=prof, status=CourseStatus.PUBLISHED)
    student = _user("awa@acathecpa.test", roles["student"])
    return Certificate.objects.create(
        user=student, course=course, issue_date=timezone.now(),
        verification_code="CERT-ABC123", certificate_url="/certificates/verify/CERT-ABC123",
    )


def test_holder_downloads_a_real_pdf(certificate):
    resp = _client(certificate.user).get(f"{API}/certificates/{certificate.id}/pdf")
    assert resp.status_code == 200
    assert resp["Content-Type"] == "application/pdf"
    assert "attachment" in resp["Content-Disposition"] and "CERT-ABC123" in resp["Content-Disposition"]
    assert resp.content.startswith(b"%PDF")


def test_other_students_cannot_download_it(certificate, roles):
    other = _user("autre@acathecpa.test", roles["student"])
    assert _client(other).get(f"{API}/certificates/{certificate.id}/pdf").status_code == 404
    assert APIClient().get(f"{API}/certificates/{certificate.id}/pdf").status_code == 401


def test_admin_can_download_it(certificate, roles):
    admin = _user("admin@acathecpa.test", roles["admin"])
    assert _client(admin).get(f"{API}/certificates/{certificate.id}/pdf").status_code == 200


@override_settings(FRONTEND_URL="https://acathecpa.org", PROJECT_NAME="ACATHECPA")
def test_certificate_list_gives_display_fields(certificate):
    CertificateSettings(signatory_name="Pr Jean Dossou", signatory_title="Directeur académique").save()
    resp = _client(certificate.user).get(f"{API}/courses/me/certificates")
    assert resp.status_code == 200
    row = resp.data[0]
    assert row["holder_name"] == "Awa Koné"
    assert row["institution"] == "ACATHECPA"
    assert row["verification_url"] == "https://acathecpa.org/certificates/verify/CERT-ABC123"
    assert row["signatory_name"] == "Pr Jean Dossou"
    assert row["signatory_title"] == "Directeur académique"


def test_pdf_with_html_in_name_and_title_is_still_a_pdf(certificate):
    # Le PDF n'interprète aucun HTML : un nom piégé est imprimé tel quel.
    certificate.user.name = '<img src=x onerror="alert(1)">'
    certificate.user.save()
    certificate.course.title = "<script>alert(1)</script>"
    certificate.course.save()
    assert render_certificate_pdf(certificate).startswith(b"%PDF")


# --------------------------------------------------------------------------- #
# Paramètres > Certificats : signataire modifiable par l'administration
# --------------------------------------------------------------------------- #
SETTINGS_URL = f"{API}/settings/certificates"


def test_signatory_defaults_without_any_setting(certificate):
    row = _client(certificate.user).get(f"{API}/courses/me/certificates").data[0]
    assert row["signatory_name"] == ""
    assert row["signatory_title"] == "Directeur académique"


def test_admin_reads_and_updates_the_signatory(certificate, roles):
    admin = _user("admin@acathecpa.test", roles["admin"], name="Admin Test")
    client = _client(admin)
    assert client.get(SETTINGS_URL).data["signatory_title"] == "Directeur académique"

    resp = client.patch(SETTINGS_URL, {"signatory_name": "  Pr Jean Dossou ", "signatory_title": "Recteur"},
                        format="json")
    assert resp.status_code == 200
    assert resp.data["signatory_name"] == "Pr Jean Dossou"
    assert resp.data["signatory_title"] == "Recteur"
    assert resp.data["updated_by_name"] == "Admin Test"

    # Le certificat de l'étudiant affiche aussitôt le nouveau signataire.
    row = _client(certificate.user).get(f"{API}/courses/me/certificates").data[0]
    assert (row["signatory_name"], row["signatory_title"]) == ("Pr Jean Dossou", "Recteur")
    assert render_certificate_pdf(certificate).startswith(b"%PDF")

    entry = AuditLog.objects.get(action="settings.certificates_updated")
    assert entry.actor == admin
    assert entry.details["changes"]["signatory_title"] == {"old": "Directeur académique", "new": "Recteur"}


def test_signatory_title_is_required(roles):
    admin = _user("admin@acathecpa.test", roles["admin"])
    resp = _client(admin).patch(SETTINGS_URL, {"signatory_title": "   "}, format="json")
    assert resp.status_code == 400
    assert "signatory_title" in resp.data
    assert CertificateSettings.load().signatory_title == "Directeur académique"


def test_saving_without_change_writes_no_audit_entry(roles):
    admin = _user("admin@acathecpa.test", roles["admin"])
    _client(admin).patch(SETTINGS_URL, {"signatory_title": "Directeur académique"}, format="json")
    assert not AuditLog.objects.filter(action="settings.certificates_updated").exists()


def test_only_admins_reach_the_certificate_settings(roles):
    student = _user("eleve@acathecpa.test", roles["student"])
    prof = _user("prof2@acathecpa.test", roles["professor"])
    for user in (student, prof):
        client = _client(user)
        assert client.get(SETTINGS_URL).status_code == 403
        assert client.patch(SETTINGS_URL, {"signatory_name": "Pirate"}, format="json").status_code == 403
    assert APIClient().get(SETTINGS_URL).status_code == 401
    assert CertificateSettings.load().signatory_name == ""


def test_dates_are_written_in_french():
    from datetime import datetime

    assert french_date(datetime(2026, 12, 1)) == "1er décembre 2026"
    assert french_date(datetime(2026, 8, 15)) == "15 août 2026"


# --------------------------------------------------------------------------- #
# Correction des quiz
# --------------------------------------------------------------------------- #
@pytest.fixture
def quiz(roles):
    from apps.courses.models import CourseSection, CourseTest, TestQuestion

    prof = _user("prof2@acathecpa.test", roles["professor"])
    course = Course.objects.create(title="Doctrine", instructor=prof, status=CourseStatus.PUBLISHED)
    section = CourseSection.objects.create(course=course, title="Quiz", order=1)
    test = CourseTest.objects.create(section=section, title="Quiz final", passing_score=100, max_attempts=2)
    TestQuestion.objects.create(
        test=test, question_text="2 + 2 ?", points=1,
        options=[{"text": "3", "is_correct": False}, {"text": "4", "is_correct": True}],
    )
    return test


def _enrolled(roles, test, email="eleve@acathecpa.test"):
    from apps.enrollments.models import Enrollment

    student = _user(email, roles["student"])
    Enrollment.objects.create(user=student, course=test.section.course)
    return student


def _answer(client, test, option):
    question = test.questions.first()
    return client.post(
        f"{API}/courses/{test.section.course_id}/tests/{test.id}/attempt",
        {"answers": [{"question_id": question.id, "answer": option}]}, format="json",
    )


def test_correction_is_locked_while_attempts_remain(roles, quiz):
    client = _client(_enrolled(roles, quiz))
    url = f"{API}/courses/{quiz.section.course_id}/tests/{quiz.id}/correction"
    assert client.get(url).status_code == 403  # pas encore de tentative
    assert _answer(client, quiz, 0).status_code == 200  # raté, une tentative reste
    resp = client.get(url)
    assert resp.status_code == 403 and resp.data["code"] == "CorrectionLocked"


def test_correction_after_success(roles, quiz):
    client = _client(_enrolled(roles, quiz))
    assert _answer(client, quiz, 1).data["test_attempts"][0]["passed"] is True
    resp = client.get(f"{API}/courses/{quiz.section.course_id}/tests/{quiz.id}/correction")
    assert resp.status_code == 200
    assert resp.data["questions"][0]["correct_options"] == [1]


def test_correction_after_last_failed_attempt(roles, quiz):
    client = _client(_enrolled(roles, quiz))
    _answer(client, quiz, 0)
    _answer(client, quiz, 0)
    resp = client.get(f"{API}/courses/{quiz.section.course_id}/tests/{quiz.id}/correction")
    assert resp.status_code == 200


def test_correction_needs_enrolment(roles, quiz):
    outsider = _user("dehors@acathecpa.test", roles["student"])
    resp = _client(outsider).get(f"{API}/courses/{quiz.section.course_id}/tests/{quiz.id}/correction")
    assert resp.status_code == 403
