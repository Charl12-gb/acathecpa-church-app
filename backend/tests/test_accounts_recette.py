"""
Accounts fixes from the acceptance tests (recette): sign-up checks, phone
numbers, French messages and emails, invitations, limits, notification
preferences, public figures and audit of user management.
"""
from __future__ import annotations

import pytest
from django.core import mail
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.accounts import services
from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.courses.models import Course, CourseStatus
from apps.enrollments.models import Certificate
from apps.permissions.models import Role

API = "/api/v1"


@pytest.fixture
def roles(db):
    call_command("seed_permissions", verbosity=0)
    return {r.name: r for r in Role.objects.all()}


def _user(email, role, password="Password123!", **extra):
    user = User(email=email, name=extra.pop("name", email.split("@")[0].title()), role=role, **extra)
    user.set_password(password)
    user.save()
    return user


def _client(user=None):
    client = APIClient()
    if user is not None:
        client.force_authenticate(user)
    return client


def _sign_up(**overrides):
    payload = {
        "name": "Awa Koné", "email": "awa@acathecpa.test", "phone": "+229 01 90 00 00 01",
        "country": "Bénin", "password": "Password123!",
    }
    payload.update(overrides)
    return APIClient().post(f"{API}/auth/register", payload, format="json")


def _login(username, password="Password123!"):
    return APIClient().post(f"{API}/auth/login", {"username": username, "password": password})


def _token_from(body, marker):
    return body.split(marker)[1].split()[0].split("&")[0]


# --------------------------------------------------------------------------- #
# Seeds (2b)
# --------------------------------------------------------------------------- #
def test_seeded_admin_is_verified_even_when_it_already_existed(roles):
    call_command("seed_default_user", email="boss@acathecpa.test", password="Admin123", verbosity=0)
    assert User.objects.get(email="boss@acathecpa.test").email_verified is True

    User.objects.filter(email="boss@acathecpa.test").update(email_verified=False)
    call_command("seed_default_user", email="boss@acathecpa.test", password="Admin123", verbosity=0)
    assert User.objects.get(email="boss@acathecpa.test").email_verified is True


def test_demo_accounts_are_verified(roles):
    _user("student@example.com", roles["student"])  # existed before, not verified
    call_command("seed_demo_data", verbosity=0)
    demo = User.objects.filter(email__in=["student@example.com", "prof1@example.com", "prof2@example.com",
                                          "prof3@example.com"])
    assert demo.count() == 4
    assert all(u.email_verified for u in demo)


# --------------------------------------------------------------------------- #
# Sign-up (9b, 10a, 10b)
# --------------------------------------------------------------------------- #
def test_sign_up_without_birthdate_stores_a_normalised_phone(roles):
    resp = _sign_up()
    assert resp.status_code == 201, resp.data
    user = User.objects.get(email="awa@acathecpa.test")
    assert (user.phone, user.country, user.birthdate) == ("+2290190000001", "Bénin", None)


@pytest.mark.parametrize("phone", ["abcde", "+229 abc", "12", "0197000000"])
def test_sign_up_refuses_an_invalid_phone(roles, phone):
    resp = _sign_up(phone=phone)
    assert resp.status_code == 400
    assert "indicatif du pays" in resp.data["phone"][0]


def test_sign_up_requires_a_country_and_a_long_enough_password(roles):
    resp = _sign_up(country="", password="court")
    assert resp.status_code == 400
    assert "country" in resp.data and "password" in resp.data
    assert "8" in str(resp.data["password"][0])


def test_sign_up_messages_are_in_french(roles):
    _user("awa@acathecpa.test", roles["student"], phone="+2290190000001")
    resp = _sign_up(phone="2290190000001")
    assert resp.data["email"] == ["Un compte existe déjà avec cette adresse email."]
    assert resp.data["phone"] == ["Un compte existe déjà avec ce numéro de téléphone."]


def test_birthdate_must_be_a_past_date(roles):
    assert _sign_up(birthdate="2999-01-01").status_code == 400
    assert _sign_up(birthdate="12/04/1998").status_code == 400
    resp = _sign_up(birthdate="1998-04-12")
    assert resp.status_code == 201 and resp.data["birthdate"] == "1998-04-12"


# --------------------------------------------------------------------------- #
# Login (11b, 25a, 25b)
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("typed", ["+22990000000", "22990000000", "+229 90 00 00 00", "00229 90-00-00-00"])
def test_login_by_phone_with_or_without_plus(roles, typed):
    _user("awa@acathecpa.test", roles["student"], phone="+22990000000")
    assert _login(typed).status_code == 200


def test_login_by_phone_finds_numbers_stored_before_normalisation(roles):
    _user("awa@acathecpa.test", roles["student"], phone="22990000000")
    assert _login("+229 90 00 00 00").status_code == 200


def test_login_errors_are_in_french(roles):
    _user("awa@acathecpa.test", roles["student"], is_active=False)
    resp = _login("awa@acathecpa.test")
    assert resp.status_code == 400 and "désactivé" in resp.data["detail"]
    resp = _login("awa@acathecpa.test", "mauvais")
    assert resp.status_code == 401 and "incorrect" in resp.data["detail"]


def test_lockout_says_how_long_to_wait(roles):
    _user("awa@acathecpa.test", roles["student"], phone="+22990000000")
    for typed in ["+22990000000", "22990000000", "+229 90 00 00 00", "22990000000", "+22990000000"]:
        assert _login(typed, "mauvais").status_code == 401
    resp = _login("22990000000")  # same account, whatever the way it is typed
    assert resp.status_code == 429
    assert "Réessayez dans 15 minutes" in resp.data["detail"]
    assert 0 < resp.data["retry_after"] <= 15 * 60 and resp["Retry-After"]


# --------------------------------------------------------------------------- #
# Password reset and emails (11c, 24a)
# --------------------------------------------------------------------------- #
def test_forgot_and_reset_password_are_in_french(roles):
    user = _user("awa@acathecpa.test", roles["student"], name="Awa")
    resp = APIClient().post(f"{API}/auth/forgot-password", {"email": user.email}, format="json")
    assert resp.data["message"].startswith("Si un compte existe avec cette adresse")
    # Same answer for an unknown address.
    unknown = APIClient().post(f"{API}/auth/forgot-password", {"email": "x@acathecpa.test"}, format="json")
    assert unknown.data == resp.data

    sent = mail.outbox[-1]
    assert sent.subject == "Réinitialisation de votre mot de passe - ACATHECPA"
    assert sent.from_email == "ACATHECPA <no-reply@acathecpa.local>"
    assert sent.body.startswith("Bonjour Awa,") and "L'équipe ACATHECPA" in sent.body

    bad = APIClient().post(f"{API}/auth/reset-password", {"token": "faux", "new_password": "Nouveau123!"},
                           format="json")
    assert bad.status_code == 400 and "invalide" in bad.data["detail"]

    token = _token_from(sent.body, "reset-password?token=")
    ok = APIClient().post(f"{API}/auth/reset-password", {"token": token, "new_password": "Nouveau123!"},
                          format="json")
    assert ok.data["message"] == "Mot de passe enregistré. Vous pouvez maintenant vous connecter."
    assert mail.outbox[-1].subject == "Votre mot de passe ACATHECPA a été modifié"


def test_no_email_mentions_the_old_default_name(roles):
    user = _user("awa@acathecpa.test", roles["student"])
    _sign_up(email="new@acathecpa.test")
    APIClient().post(f"{API}/auth/forgot-password", {"email": user.email}, format="json")
    _client(user).post(f"{API}/auth/change-password", {"current_password": "Password123!",
                                                       "new_password": "Nouveau123!"}, format="json")
    assert len(mail.outbox) == 3
    for sent in mail.outbox:
        assert "Django" not in sent.subject + sent.body + sent.from_email
        assert sent.from_email.startswith("ACATHECPA <")
        assert "Hi " not in sent.body and "Thanks" not in sent.body


# --------------------------------------------------------------------------- #
# Confirmation email sent again (23c)
# --------------------------------------------------------------------------- #
def test_confirmation_link_at_most_once_a_minute(roles):
    user = _user("awa@acathecpa.test", roles["student"])
    client = _client(user)
    assert client.post(f"{API}/auth/resend-verification").status_code == 200
    resp = client.post(f"{API}/auth/resend-verification")
    assert resp.status_code == 429
    assert "Patientez" in resp.data["detail"] and 0 < resp.data["retry_after"] <= 60
    assert len(mail.outbox) == 1


# --------------------------------------------------------------------------- #
# Account created by an administrator (24d, 13a)
# --------------------------------------------------------------------------- #
def test_admin_created_account_with_a_password_gets_no_invitation(roles):
    # Même règle que les pages Utilisateurs et Professeurs : l'admin communique le mot de passe.
    admin = _user("admin@acathecpa.test", roles["admin"])
    resp = _client(admin).post(f"{API}/auth/register", {
        "email": "avecmdp@acathecpa.test", "name": "Avec Mot de passe", "password": "Cantique-de-Moise-7",
    }, format="json")
    assert resp.status_code == 201, resp.data
    assert len(mail.outbox) == 0
    assert _login("avecmdp@acathecpa.test", "Cantique-de-Moise-7").status_code == 200


def test_admin_created_account_gets_an_invitation_to_choose_a_password(roles):
    admin = _user("admin@acathecpa.test", roles["admin"])
    resp = _client(admin).post(f"{API}/auth/register", {
        "email": "nouveau@acathecpa.test", "name": "Nouveau Formateur", "role": "professor",
    }, format="json")
    assert resp.status_code == 201, resp.data
    invited = User.objects.get(email="nouveau@acathecpa.test")
    assert invited.role.name == "professor" and not invited.has_usable_password()

    assert len(mail.outbox) == 1  # the invitation only, no separate confirmation email
    sent = mail.outbox[0]
    assert "choisissez votre mot de passe" in sent.subject
    assert "compte formateur" in sent.body and "valable 7 jours" in sent.body
    assert "reset-password?token=" in sent.body and "&invitation=1" in sent.body

    token = _token_from(sent.body, "reset-password?token=")
    resp = APIClient().post(f"{API}/auth/reset-password", {"token": token, "new_password": "MonSecret456!"},
                            format="json")
    assert resp.status_code == 200
    invited.refresh_from_db()
    assert invited.check_password("MonSecret456!") and invited.email_verified is True
    assert _login("nouveau@acathecpa.test", "MonSecret456!").status_code == 200

    entry = AuditLog.objects.get(action="user.created")
    assert (entry.actor_email, entry.target_label, entry.details["role"]) == (
        "admin@acathecpa.test", "nouveau@acathecpa.test", "professor")


def test_public_sign_up_still_requires_a_password(roles):
    resp = _sign_up(password="")
    assert resp.status_code == 400 and "password" in resp.data


def test_admin_changes_on_a_user_are_journaled(roles):
    admin = _user("admin@acathecpa.test", roles["admin"])
    student = _user("eleve@acathecpa.test", roles["student"])
    client = _client(admin)
    assert client.patch(f"{API}/users/{student.id}", {"name": "Awa K.", "country": "Bénin"},
                        format="json").status_code == 200
    assert client.patch(f"{API}/users/{student.id}", {"is_active": False}, format="json").status_code == 200
    assert client.patch(f"{API}/users/{student.id}", {"is_active": True}, format="json").status_code == 200

    actions = list(AuditLog.objects.order_by("id").values_list("action", flat=True))
    assert actions == ["user.updated", "user.deactivated", "user.reactivated"]
    assert AuditLog.objects.get(action="user.updated").details["fields"] == ["Nom", "Pays"]


def test_admin_phone_update_is_checked_and_normalised(roles):
    admin = _user("admin@acathecpa.test", roles["admin"])
    student = _user("eleve@acathecpa.test", roles["student"])
    client = _client(admin)
    assert client.patch(f"{API}/users/{student.id}", {"phone": "abcde"}, format="json").status_code == 400
    assert client.patch(f"{API}/users/{student.id}", {"phone": "229 97 00 00 00"}, format="json").status_code == 200
    student.refresh_from_db()
    assert student.phone == "+22997000000"


def test_only_account_managers_create_users_through_the_users_endpoint(roles):
    # POST /users/ sert à la page Utilisateurs ; il faut le droit « Créer un utilisateur ».
    student = _user("eleve@acathecpa.test", roles["student"])
    count = User.objects.count()
    assert _client(student).post(f"{API}/users/", {"email": "x@acathecpa.test", "name": "X"},
                                 format="json").status_code == 403
    assert User.objects.count() == count


# --------------------------------------------------------------------------- #
# Notification preferences (23a)
# --------------------------------------------------------------------------- #
def test_notification_preferences_are_saved(roles):
    user = _user("eleve@acathecpa.test", roles["student"])
    client = _client(user)
    assert client.get(f"{API}/auth/notification-preferences").data == {
        "notify_live_sessions": True, "notify_newsletter": False}
    resp = client.patch(f"{API}/auth/notification-preferences",
                        {"notify_live_sessions": False, "notify_newsletter": True}, format="json")
    assert resp.status_code == 200
    user.refresh_from_db()
    assert (user.notify_live_sessions, user.notify_newsletter) == (False, True)
    assert APIClient().get(f"{API}/auth/notification-preferences").status_code == 401


def test_profile_phone_is_checked(roles):
    user = _user("eleve@acathecpa.test", roles["student"])
    client = _client(user)
    assert client.patch(f"{API}/auth/users/me", {"phone": "abcde"}, format="json").status_code == 400
    assert client.patch(f"{API}/auth/users/me", {"phone": "+229 97 00 00 01"}, format="json").status_code == 200
    user.refresh_from_db()
    assert user.phone == "+22997000001"


# --------------------------------------------------------------------------- #
# Public figures for the home page (5c)
# --------------------------------------------------------------------------- #
def test_public_stats_count_real_data_only(roles):
    from django.core.cache import cache

    prof = _user("prof@acathecpa.test", roles["professor"])
    _user("old.prof@acathecpa.test", roles["professor"], is_active=False)
    s1 = _user("a@acathecpa.test", roles["student"], country="Bénin")
    _user("b@acathecpa.test", roles["student"], country="Togo")
    _user("c@acathecpa.test", roles["student"], country="Bénin")
    published = Course.objects.create(title="Publié", instructor=prof, status=CourseStatus.PUBLISHED)
    Course.objects.create(title="Brouillon", instructor=prof, status=CourseStatus.DRAFT)
    Certificate.objects.create(user=s1, course=published, verification_code="CERT-STATS0001")

    cache.clear()
    resp = APIClient().get(f"{API}/stats")
    assert resp.status_code == 200
    assert resp.data == {"courses": 1, "professors": 1, "students": 3, "certificates": 1, "countries": 2}


# --------------------------------------------------------------------------- #
# Phone helper
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("raw, expected", [
    ("+229 01 90 00 00 01", "+2290190000001"),
    ("22990000000", "+22990000000"),
    ("00229.90.00.00.00", "+22990000000"),
    ("", None),
    (None, None),
])
def test_normalize_phone(raw, expected):
    assert services.normalize_phone(raw) == expected


# --------------------------------------------------------------------------- #
# No HTML in names (12m)
# --------------------------------------------------------------------------- #
NAME_ERROR = "Le nom ne peut pas contenir les caractères < ou >."


@pytest.mark.parametrize("name", ["<b>Awa</b>", "Awa <script>alert(1)</script>", "Awa > Koné"])
def test_names_with_html_are_refused_everywhere(roles, name):
    resp = _sign_up(name=name)
    assert resp.status_code == 400 and resp.data["name"] == [NAME_ERROR]

    admin = _user("admin@acathecpa.test", roles["admin"])
    student = _user("eleve@acathecpa.test", roles["student"], name="Awa Koné")
    resp = _client(admin).post(f"{API}/auth/register", {"email": "x@acathecpa.test", "name": name,
                                                       "role": "student"}, format="json")
    assert resp.status_code == 400 and resp.data["name"] == [NAME_ERROR]
    resp = _client(admin).patch(f"{API}/users/{student.id}", {"name": name}, format="json")
    assert resp.status_code == 400 and resp.data["name"] == [NAME_ERROR]
    resp = _client(student).patch(f"{API}/auth/users/me", {"name": name}, format="json")
    assert resp.status_code == 400 and resp.data["name"] == [NAME_ERROR]

    student.refresh_from_db()
    assert student.name == "Awa Koné"
    assert not User.objects.filter(email="x@acathecpa.test").exists()


def test_ordinary_names_are_kept(roles):
    resp = _sign_up(name="  Marie-Laure N'Guessan  ")
    assert resp.status_code == 201
    assert User.objects.get(email="awa@acathecpa.test").name == "Marie-Laure N'Guessan"
