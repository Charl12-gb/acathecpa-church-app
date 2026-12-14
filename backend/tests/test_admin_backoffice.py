"""
Administration back office: moderation of every course, audit log and roles
readable by admins, professors' names, team social links, dashboard labels and
the category seed.
"""
from __future__ import annotations

import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.courses.models import Category, Course, CourseLesson, CourseSection, CourseStatus, LessonType
from apps.enrollments.models import Enrollment
from apps.permissions.models import Permission, Role
from apps.team.models import TeamMember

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


def _client(user=None):
    client = APIClient()
    if user is not None:
        client.force_authenticate(user)
    return client


@pytest.fixture
def people(roles):
    return {
        "admin": _user("admin@acathecpa.test", roles["admin"]),
        "super": _user("super@acathecpa.test", roles["super_admin"]),
        "prof": _user("prof@acathecpa.test", roles["professor"], name="Prof. Kouassi"),
        "prof2": _user("prof2@acathecpa.test", roles["professor"], name="Prof. Diallo"),
        "student": _user("eleve@acathecpa.test", roles["student"], name="Awa Koné"),
    }


def _course(prof, title="Homilétique", status=CourseStatus.DRAFT, with_lesson=False, **extra):
    course = Course.objects.create(title=title, instructor=prof, status=status, **extra)
    if with_lesson:
        section = CourseSection.objects.create(course=course, title="S1", order=1)
        CourseLesson.objects.create(section=section, title="L1", type=LessonType.TEXT, order=1)
    return course


# --------------------------------------------------------------------------- #
# All courses (admin moderation)
# --------------------------------------------------------------------------- #
ADMIN_COURSES = f"{API}/admin/courses"


def test_admin_course_endpoints_are_reserved_to_the_administration(people):
    course = _course(people["prof"])
    urls = [ADMIN_COURSES, f"{ADMIN_COURSES}/options"]
    for url in urls:
        assert _client().get(url).status_code == 401
        assert _client(people["prof"]).get(url).status_code == 403
        assert _client(people["student"]).get(url).status_code == 403
        assert _client(people["admin"]).get(url).status_code == 200
        assert _client(people["super"]).get(url).status_code == 200

    detail = f"{ADMIN_COURSES}/{course.id}"
    for user in (people["prof"], people["student"]):
        assert _client(user).patch(detail, {"status": "published"}, format="json").status_code == 403
        assert _client(user).delete(detail).status_code == 403
    assert _client().delete(detail).status_code == 401
    assert Course.objects.filter(pk=course.pk, status=CourseStatus.DRAFT).exists()


def test_admin_lists_every_course_with_students_search_and_status(people):
    published = _course(people["prof"], "Théologie pastorale", CourseStatus.PUBLISHED, price=5000,
                        category="Pastorale & Conseil")
    _course(people["prof2"], "Brouillon de Diallo")
    Enrollment.objects.create(user=people["student"], course=published)

    rows = _client(people["admin"]).get(ADMIN_COURSES).data
    assert {r["title"] for r in rows} == {"Théologie pastorale", "Brouillon de Diallo"}
    row = next(r for r in rows if r["title"] == "Théologie pastorale")
    assert row["students_count"] == 1
    assert row["instructor"] == {"id": people["prof"].id, "name": "Prof. Kouassi",
                                 "email": "prof@acathecpa.test", "role": "professor"}
    assert row["price"] == 5000 and row["category"] == "Pastorale & Conseil"

    drafts = _client(people["admin"]).get(ADMIN_COURSES, {"status": "draft"}).data
    assert [r["title"] for r in drafts] == ["Brouillon de Diallo"]
    by_prof = _client(people["admin"]).get(ADMIN_COURSES, {"search": "diallo"}).data
    assert [r["title"] for r in by_prof] == ["Brouillon de Diallo"]

    options = _client(people["admin"]).get(f"{ADMIN_COURSES}/options").data
    assert "draft" in options["statuses"] and "published" in options["statuses"]
    emails = {i["email"] for i in options["instructors"]}
    assert {"prof@acathecpa.test", "prof2@acathecpa.test", "admin@acathecpa.test"} <= emails
    assert "eleve@acathecpa.test" not in emails


def test_admin_changes_the_status_of_a_course_and_it_is_logged(people):
    empty = _course(people["prof"], "Cours vide")
    ready = _course(people["prof"], "Cours prêt", with_lesson=True)
    c = _client(people["admin"])

    refused = c.patch(f"{ADMIN_COURSES}/{empty.id}", {"status": "published"}, format="json")
    assert refused.status_code == 400
    assert "Ajoutez au moins une leçon" in refused.data["detail"]

    resp = c.patch(f"{ADMIN_COURSES}/{ready.id}", {"status": "published"}, format="json")
    assert resp.status_code == 200 and resp.data["status"] == "published"
    resp = c.patch(f"{ADMIN_COURSES}/{ready.id}", {"status": "draft"}, format="json")
    assert resp.data["status"] == "draft"
    assert c.patch(f"{ADMIN_COURSES}/{ready.id}", {"status": "supprimé"}, format="json").status_code == 400

    logs = list(AuditLog.objects.filter(action="course.status_changed").order_by("id").values_list("details", flat=True))
    assert logs == [{"old": "draft", "new": "published"}, {"old": "published", "new": "draft"}]


def test_admin_reassigns_a_course_to_another_professor(people):
    course = _course(people["prof"])
    c = _client(people["admin"])

    assert c.patch(f"{ADMIN_COURSES}/{course.id}", {"instructor_id": people["student"].id}, format="json").status_code == 400
    people["prof2"].is_active = False
    people["prof2"].save()
    assert c.patch(f"{ADMIN_COURSES}/{course.id}", {"instructor_id": people["prof2"].id}, format="json").status_code == 400

    people["prof2"].is_active = True
    people["prof2"].save()
    resp = c.patch(f"{ADMIN_COURSES}/{course.id}", {"instructor_id": people["prof2"].id}, format="json")
    assert resp.status_code == 200 and resp.data["instructor"]["id"] == people["prof2"].id
    course.refresh_from_db()
    assert course.instructor_id == people["prof2"].id
    entry = AuditLog.objects.get(action="course.reassigned")
    assert entry.details == {"old": "prof@acathecpa.test", "new": "prof2@acathecpa.test"}
    assert entry.get_action_display() == "Cours confié à un autre formateur"


def test_admin_deletes_only_a_course_without_students(people):
    taken = _course(people["prof"], "Cours suivi", CourseStatus.PUBLISHED, is_free=True)
    Enrollment.objects.create(user=people["student"], course=taken)
    unused = _course(people["prof"], "Cours abandonné")
    c = _client(people["admin"])

    refused = c.delete(f"{ADMIN_COURSES}/{taken.id}")
    assert refused.status_code == 409
    assert "il ne peut pas être supprimé" in refused.data["detail"]
    assert Course.objects.filter(pk=taken.pk).exists()

    assert c.delete(f"{ADMIN_COURSES}/{unused.id}").status_code == 204
    assert not Course.objects.filter(pk=unused.pk).exists()
    assert AuditLog.objects.filter(action="course.deleted", target_label="Cours abandonné").exists()
    assert c.delete(f"{ADMIN_COURSES}/{unused.id}").status_code == 404


# --------------------------------------------------------------------------- #
# Audit log and roles: readable by admins, roles changed by super admins only
# --------------------------------------------------------------------------- #
def test_audit_log_is_readable_by_admins_only(people):
    url = f"{API}/audit-logs"
    assert _client().get(url).status_code == 401
    assert _client(people["prof"]).get(url).status_code == 403
    assert _client(people["student"]).get(url).status_code == 403
    assert _client(people["admin"]).get(url).status_code == 200
    assert _client(people["super"]).get(url).status_code == 200
    assert _client(people["admin"]).get(url, {"limit": "abc"}).status_code == 200


def test_account_creation_and_update_codes_have_french_labels(people):
    """The accounts views log these two codes: the journal must name them."""
    AuditLog.objects.create(actor=people["admin"], action="user.created", target_type="user",
                            target_label="nouveau@example.com")
    AuditLog.objects.create(actor=people["admin"], action="user.updated", target_type="user",
                            target_label="nouveau@example.com")
    resp = _client(people["admin"]).get(f"{API}/audit-logs")
    labels = {row["action"]: row["action_label"] for row in resp.data}
    assert labels["user.created"] == "Compte créé par un administrateur"
    assert labels["user.updated"] == "Profil modifié par un administrateur"


def test_admin_reads_roles_and_permissions_but_cannot_change_them(people, roles):
    admin = _client(people["admin"])
    for path in ("roles/", "permissions/", "role-permissions/", "user-permissions/"):
        assert admin.get(f"{API}/permissions/{path}").status_code == 200, path
        assert _client(people["prof"]).get(f"{API}/permissions/{path}").status_code == 403, path

    perm = Permission.objects.get(permission="create_content")
    payload = {"role_id": str(roles["student"].id), "permission_id": str(perm.id)}
    assert admin.post(f"{API}/permissions/role-permissions/", payload, format="json").status_code == 403
    override = {"user": people["student"].id, "permission_id": str(perm.id), "type": "Add"}
    assert admin.post(f"{API}/permissions/user-permissions/", override, format="json").status_code == 403

    assert _client(people["super"]).post(f"{API}/permissions/role-permissions/", payload, format="json").status_code == 201


# --------------------------------------------------------------------------- #
# Professors: a name is required, duplicates are reported on the field
# --------------------------------------------------------------------------- #
def test_professor_creation_requires_a_name_and_reports_duplicates_per_field(people):
    c = _client(people["admin"])
    base = {"email": "nouveau@acathecpa.test", "password": "Password123!", "specialization": "Homilétique"}

    for name in (None, "", "   "):
        payload = dict(base) if name is None else {**base, "name": name}
        resp = c.post(f"{API}/professors/", payload, format="json")
        assert resp.status_code == 400
        assert resp.data["name"] == ["Le nom du professeur est requis."]

    resp = c.post(f"{API}/professors/", {**base, "email": "prof@acathecpa.test", "name": "Doublon"}, format="json")
    assert resp.status_code == 400
    assert resp.data == {"email": ["Un compte existe déjà avec cette adresse email."]}

    bad_link = c.post(f"{API}/professors/", {**base, "name": "Jean", "social_links": {"linkedin": "pas-un-lien"}},
                      format="json")
    assert bad_link.status_code == 400 and "linkedin" in bad_link.data["social_links"]

    assert c.post(f"{API}/professors/", {**base, "name": "Jean Kouadio"}, format="json").status_code == 201


def test_professor_creation_checks_name_characters_and_phone_like_accounts(people):
    c = _client(people["admin"])
    base = {"email": "tel@acathecpa.test", "password": "Password123!", "specialization": "Homilétique",
            "name": "Jean Kouadio"}

    resp = c.post(f"{API}/professors/", {**base, "name": "<b>Jean</b>"}, format="json")
    assert resp.status_code == 400
    assert resp.data["name"] == ["Le nom ne peut pas contenir les caractères < ou >."]

    for phone in ("abc", "12"):
        resp = c.post(f"{API}/professors/", {**base, "phone": phone}, format="json")
        assert resp.status_code == 400 and "Numéro de téléphone invalide" in resp.data["phone"][0]

    resp = c.post(f"{API}/professors/", {**base, "phone": "+229 01 90 00 00 00"}, format="json")
    assert resp.status_code == 201
    assert User.objects.get(email="tel@acathecpa.test").phone == "+2290190000000"

    # Same number typed differently: already used.
    resp = c.post(f"{API}/professors/", {**base, "email": "tel2@acathecpa.test", "phone": "002290190000000"},
                  format="json")
    assert resp.status_code == 400
    assert resp.data["phone"] == ["Un compte existe déjà avec ce numéro de téléphone."]


def test_professor_deactivation_is_logged_and_shown_on_the_dashboard(people):
    """The Professors page switches a professor off through PATCH /users/<id>."""
    c = _client(people["admin"])
    assert c.patch(f"{API}/users/{people['prof'].id}", {"is_active": False}, format="json").status_code == 200
    assert AuditLog.objects.filter(action="user.deactivated", target_id=str(people["prof"].id)).exists()
    codes = [a["action"] for a in c.get(f"{API}/admin/dashboard/recent-activities").data]
    assert "user.deactivated" in codes


def test_professor_list_never_shows_na(people):
    people["prof"].name = ""
    people["prof"].save()
    rows = _client(people["admin"]).get(f"{API}/admin/dashboard/professors").data
    assert next(r for r in rows if r["id"] == people["prof"].id)["name"] == "prof@acathecpa.test"


# --------------------------------------------------------------------------- #
# Team: social links are checked
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("links, field", [
    ({"linkedin": "pas-un-lien"}, "linkedin"),
    ({"linkedin": "https://example.com/in/jean"}, "linkedin"),
    ({"twitter": "javascript:alert(1)"}, "twitter"),
    ({"facebook": "https://facebook.evil.com/jean"}, "facebook"),
    ({"email": "jean-at-exemple"}, "email"),
])
def test_team_member_social_links_are_validated(people, links, field):
    c = _client(people["admin"])
    resp = c.post(f"{API}/team/", {"name": "Jean", "title": "Directeur", "social_links": links}, format="json")
    assert resp.status_code == 400
    assert field in resp.data["social_links"]
    assert not TeamMember.objects.exists()


def test_team_member_with_valid_links_is_saved(people):
    c = _client(people["admin"])
    links = {"linkedin": "https://www.linkedin.com/in/jean", "twitter": "https://x.com/jean",
             "facebook": "", "email": "jean@exemple.com"}
    resp = c.post(f"{API}/team/", {"name": "Jean", "title": "Directeur", "social_links": links}, format="json")
    assert resp.status_code == 201, resp.data
    member = TeamMember.objects.get()
    assert member.social_links["linkedin"] == "https://www.linkedin.com/in/jean"

    resp = c.patch(f"{API}/team/{member.id}", {"social_links": {"linkedin": "pas-un-lien"}}, format="json")
    assert resp.status_code == 400
    member.refresh_from_db()
    assert member.social_links["linkedin"] == "https://www.linkedin.com/in/jean"


# --------------------------------------------------------------------------- #
# Dashboard: activity codes and French months
# --------------------------------------------------------------------------- #
def test_dashboard_activities_use_codes_and_include_back_office_actions(people):
    _course(people["prof"], "Cours récent")
    _client(people["admin"]).patch(f"{API}/users/{people['student'].id}", {"is_active": False}, format="json")

    activities = _client(people["admin"]).get(f"{API}/admin/dashboard/recent-activities").data
    codes = {a["action"] for a in activities}
    assert {"course_created", "user_registered", "user.deactivated"} <= codes
    deactivation = next(a for a in activities if a["action"] == "user.deactivated")
    assert deactivation["resource_name"] == "eleve@acathecpa.test"


def test_monthly_registrations_have_french_labels(people):
    months = _client(people["admin"]).get(f"{API}/admin/dashboard/monthly-registrations").data
    french = {"janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."}
    assert len(months) == 6
    assert all(m["month"] in french for m in months)
    assert all(len(m["month_start"]) == 10 and m["month_start"].endswith("-01") for m in months)
    assert months[-1]["count"] >= 5


# --------------------------------------------------------------------------- #
# Category seed
# --------------------------------------------------------------------------- #
def test_seed_categories_prunes_only_unused_extra_categories(people):
    Category.objects.create(name="Analytique Web")
    Category.objects.create(name="Animation")
    _course(people["prof"], category="Animation")

    call_command("seed_categories", verbosity=0)
    assert Category.objects.filter(name="Analytique Web").exists()  # no pruning by default

    call_command("seed_categories", "--prune-unused", verbosity=0)
    names = set(Category.objects.values_list("name", flat=True))
    assert "Analytique Web" not in names
    assert "Animation" in names  # used by a course: kept
    assert {"Théologie & Doctrine", "Homilétique & Prédication", "Discipulat"} <= names
