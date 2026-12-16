"""
Recette du 15/12 : socle de l'API et sécurité des connexions.

- messages « introuvable » et de session en français (config/exceptions.py) ;
- jetons liés au mot de passe : changer ou réinitialiser son mot de passe ferme
  les sessions des autres appareils (config/auth_tokens.py) ;
- règles de mot de passe appliquées partout, en français ;
- une réinitialisation réussie lève le blocage de connexion du compte ;
- relecture de sécurité : jetons émis avant un changement de mot de passe refusés
  (User.password_changed_at), limite de connexion par compte toutes adresses
  confondues, IPv6 comptées par /64, essais du mot de passe actuel limités ;
- pas d'email « mot de passe modifié » au premier mot de passe d'un compte invité ;
- cache partagé sur disque, chiffres de l'accueil gardés 60 s au plus.
"""
from __future__ import annotations

from datetime import timedelta

import pytest
from django.core import mail
from django.core.management import call_command
from django.test import RequestFactory
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts import throttle, views_stats
from apps.accounts.models import User
from apps.permissions.models import Role
from config.auth_tokens import FINGERPRINT_CLAIM

API = "/api/v1"


@pytest.fixture
def roles(db):
    call_command("seed_permissions", verbosity=0)
    return {r.name: r for r in Role.objects.all()}


def _user(email, role, password="Password123!", **extra):
    user = User(email=email, name=extra.pop("name", "Koffi Agbodjan"), role=role, email_verified=True, **extra)
    user.set_password(password)
    user.save()
    return user


def _bearer(token):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return client


def _login(username, password="Password123!", ip="10.0.0.1"):
    return APIClient(REMOTE_ADDR=ip).post(f"{API}/auth/login", {"username": username, "password": password})


def _refresh(refresh_token):
    return _bearer(refresh_token).post(f"{API}/auth/token/refresh")


def _token_from(body, marker="reset-password?token="):
    return body.split(marker)[1].split()[0].split("&")[0]


def _reset_link(email):
    APIClient().post(f"{API}/auth/forgot-password", {"email": email}, format="json")
    return _token_from(mail.outbox[-1].body)


# --------------------------------------------------------------------------- #
# 1. Messages « introuvable » en français
# --------------------------------------------------------------------------- #
def test_not_found_messages_are_in_french_per_model(roles):
    admin = _user("admin@acathecpa.test", roles["admin"])
    client = APIClient()
    client.force_authenticate(admin)

    # Le module des cours a son propre message ; il est gardé tel quel.
    assert "introuvable" in client.get(f"{API}/courses/999999").data["detail"]
    assert client.get(f"{API}/users/999999").data["detail"] == "Cet utilisateur est introuvable."
    assert client.get(f"{API}/team/999999/").data["detail"] == "Ce membre de l'équipe est introuvable."
    for path in (f"{API}/courses/999999", f"{API}/users/999999", f"{API}/team/999999/"):
        detail = client.get(path).data["detail"]
        assert "matches the given query" not in detail and "No " not in detail


def test_not_found_handler_maps_models_and_keeps_french_messages():
    from django.http import Http404
    from rest_framework.exceptions import NotFound

    from config.exceptions import api_exception_handler

    def detail(exc, view=None):
        return api_exception_handler(exc, {"view": view}).data["detail"]

    assert detail(Http404("No LiveSession matches the given query.")) == "Cette session en direct est introuvable."
    assert detail(Http404("No CourseLesson matches the given query.")) == "Cette leçon est introuvable."
    assert detail(Http404("No Payment matches the given query.")) == "Ce paiement est introuvable."
    assert detail(Http404("No Certificate matches the given query.")) == "Ce certificat est introuvable."
    assert detail(Http404("No Bidule matches the given query.")) == "Élément introuvable."
    # 404 sans message : « Élément introuvable. », ou le modèle de la vue s'il est connu.
    assert detail(Http404()) == "Élément introuvable."
    assert detail(NotFound()) == "Élément introuvable."

    class CourseView:
        from apps.courses.models import Course
        queryset = Course.objects.all()

    assert detail(NotFound(), CourseView()) == "Cette formation est introuvable."
    # Un message déjà rédigé par l'application est gardé tel quel.
    assert detail(NotFound("Profil professeur introuvable.")) == "Profil professeur introuvable."
    assert detail(Http404("Leçon introuvable.")) == "Leçon introuvable."


def test_default_drf_and_session_messages_are_in_french(roles):
    anonymous = APIClient()
    assert anonymous.get(f"{API}/auth/users/me").data["detail"] == "Informations d'authentification non fournies."
    resp = _bearer("pas-un-jeton").get(f"{API}/auth/users/me")
    assert resp.status_code == 401
    assert resp.data["detail"] == "Votre session a expiré : reconnectez-vous."
    assert "messages" not in resp.data  # plus de détail technique en anglais

    resp = anonymous.delete(f"{API}/stats")
    assert resp.status_code == 405 and "non autorisée" in resp.data["detail"]


# --------------------------------------------------------------------------- #
# 12. Jetons liés au mot de passe
# --------------------------------------------------------------------------- #
def test_login_and_refresh_issue_tokens_with_password_fingerprint(roles):
    user = _user("awa@acathecpa.test", roles["student"])
    resp = _login(user.email)
    assert resp.status_code == 200
    assert FINGERPRINT_CLAIM in RefreshToken(resp.data["refresh_token"]).payload

    refreshed = _refresh(resp.data["refresh_token"])
    assert refreshed.status_code == 200
    assert FINGERPRINT_CLAIM in RefreshToken(refreshed.data["refresh_token"]).payload
    assert _bearer(refreshed.data["access_token"]).get(f"{API}/auth/users/me").status_code == 200


def test_tokens_without_fingerprint_keep_working(roles):
    """Jetons émis avant la mise en ligne, ou fabriqués par RefreshToken.for_user (outils, tests)."""
    user = _user("awa@acathecpa.test", roles["student"])
    old = RefreshToken.for_user(user)
    assert FINGERPRINT_CLAIM not in old.payload
    assert _bearer(str(old.access_token)).get(f"{API}/auth/users/me").status_code == 200

    refreshed = _refresh(str(old))
    assert refreshed.status_code == 200
    # Il ne reçoit jamais d'empreinte au rafraîchissement (sinon un jeton volé
    # recevrait celle du nouveau mot de passe et survivrait au changement).
    assert FINGERPRINT_CLAIM not in RefreshToken(refreshed.data["refresh_token"]).payload
    assert _bearer(refreshed.data["access_token"]).get(f"{API}/auth/users/me").status_code == 200


def _legacy_account(user):
    """Compte d'avant cette version : aucune date de changement de mot de passe."""
    User.objects.filter(pk=user.pk).update(password_changed_at=None)
    user.refresh_from_db()
    return user


def _issued_an_hour_ago(user):
    """Jeton sans empreinte d'une session ouverte avant la mise en ligne."""
    token = RefreshToken.for_user(user)
    token.set_iat(at_time=timezone.now() - timedelta(hours=1))
    return token


def test_token_without_fingerprint_is_refused_after_a_password_change(roles):
    """Relecture M1 : un jeton volé, émis avant la mise en ligne, ne survit plus au changement."""
    user = _legacy_account(_user("awa@acathecpa.test", roles["student"]))
    stolen = _issued_an_hour_ago(user)
    stolen_access = stolen.access_token
    stolen_access.set_iat(at_time=timezone.now() - timedelta(hours=1))
    assert _bearer(str(stolen_access)).get(f"{API}/auth/users/me").status_code == 200   # avant le changement

    # La victime change son mot de passe sur un autre appareil.
    client = APIClient()
    client.force_authenticate(user)
    assert client.post(f"{API}/auth/change-password", {"current_password": "Password123!",
                                                       "new_password": "Nouveau!Mot2Passe"},
                       format="json").status_code == 200
    user.refresh_from_db()
    assert user.password_changed_at is not None

    refused = APIClient().post(f"{API}/auth/token/refresh", {"refresh_token": str(stolen)}, format="json")
    assert refused.status_code == 401 and refused.data["code"] == "password_changed"
    assert refused.data["detail"] == "Votre mot de passe a été modifié : reconnectez-vous."
    assert _bearer(str(stolen_access)).get(f"{API}/auth/users/me").status_code == 401

    # Un jeton fabriqué APRÈS le changement (outils, tests) reste accepté.
    fresh = RefreshToken.for_user(user)
    assert _bearer(str(fresh.access_token)).get(f"{API}/auth/users/me").status_code == 200
    assert _refresh(str(fresh)).status_code == 200


def test_reset_and_invitation_record_the_password_change(roles):
    user = _legacy_account(_user("awa@acathecpa.test", roles["student"]))
    stolen = _issued_an_hour_ago(user)
    token = _reset_link(user.email)
    assert APIClient().post(f"{API}/auth/reset-password", {"token": token, "new_password": "Nouveau-Mot-2026"},
                            format="json").status_code == 200
    user.refresh_from_db()
    assert user.password_changed_at is not None
    assert _refresh(str(stolen)).status_code == 401

    admin = _user("admin@acathecpa.test", roles["admin"])
    client = APIClient()
    client.force_authenticate(admin)
    client.post(f"{API}/auth/register", {"email": "nouveau@acathecpa.test", "name": "Ruth Mensah",
                                         "role": "professor"}, format="json")
    invitation = _token_from(mail.outbox[-1].body)
    assert User.objects.get(email="nouveau@acathecpa.test").password_changed_at is None   # pas encore de mot de passe
    assert APIClient().post(f"{API}/auth/reset-password", {"token": invitation, "new_password": "Psaume-23-Berger"},
                            format="json").status_code == 200
    assert User.objects.get(email="nouveau@acathecpa.test").password_changed_at is not None


def test_password_set_by_an_administrator_closes_the_old_sessions(roles):
    """Pages Utilisateurs et Professeurs : la règle est dans User.set_password, aucun chemin ne l'oublie."""
    admin = _user("admin@acathecpa.test", roles["admin"])
    user = _legacy_account(_user("awa@acathecpa.test", roles["student"]))
    old = _issued_an_hour_ago(user)
    assert _refresh(str(old)).status_code == 200   # session encore ouverte

    client = APIClient()
    client.force_authenticate(admin)
    assert client.patch(f"{API}/users/{user.id}", {"password": "Psaume-91-Refuge"}, format="json").status_code == 200
    user.refresh_from_db()
    assert user.password_changed_at is not None
    refused = _refresh(str(old))
    assert refused.status_code == 401 and refused.data["code"] == "password_changed"
    assert _login(user.email, "Psaume-91-Refuge").status_code == 200


def test_changing_password_signs_out_other_devices_but_not_this_one(roles):
    user = _user("awa@acathecpa.test", roles["student"])
    phone = _login(user.email).data            # autre appareil
    laptop = _login(user.email).data           # appareil qui change le mot de passe

    resp = _bearer(laptop["access_token"]).post(f"{API}/auth/change-password", {
        "current_password": "Password123!", "new_password": "Nouveau-Mot-2026",
    }, format="json")
    assert resp.status_code == 200
    assert resp.data["message"] == "Mot de passe modifié. Vos autres appareils ont été déconnectés."

    # L'autre appareil : accès et rafraîchissement refusés (401 = session expirée côté site).
    other = _bearer(phone["access_token"]).get(f"{API}/auth/users/me")
    assert other.status_code == 401
    assert other.data["detail"] == "Votre mot de passe a été modifié : reconnectez-vous."
    assert _refresh(phone["refresh_token"]).status_code == 401
    # Les anciens jetons de cet appareil aussi : il utilise ceux de la réponse.
    assert _refresh(laptop["refresh_token"]).status_code == 401
    assert _bearer(resp.data["access_token"]).get(f"{API}/auth/users/me").status_code == 200
    assert _refresh(resp.data["refresh_token"]).status_code == 200


def test_reset_password_signs_out_every_device(roles):
    user = _user("awa@acathecpa.test", roles["student"])
    session = _login(user.email).data
    token = _reset_link(user.email)
    resp = APIClient().post(f"{API}/auth/reset-password", {"token": token, "new_password": "Nouveau-Mot-2026"},
                            format="json")
    assert resp.status_code == 200
    assert _bearer(session["access_token"]).get(f"{API}/auth/users/me").status_code == 401
    refused = _refresh(session["refresh_token"])
    assert refused.status_code == 401 and refused.data["code"] == "password_changed"
    assert _login(user.email, "Nouveau-Mot-2026").status_code == 200


# --------------------------------------------------------------------------- #
# 13. Règles de mot de passe, en français
# --------------------------------------------------------------------------- #
COMMON = "Ce mot de passe est trop courant : choisissez-en un plus difficile à deviner."
DIGITS = "Le mot de passe ne doit pas contenir que des chiffres."
SIMILAR = "Le mot de passe ressemble trop à vos informations personnelles (nom, email ou téléphone)."


def test_sign_up_applies_password_rules(roles):
    payload = {"name": "Koffi Agbodjan", "email": "koffi.agbodjan@acathecpa.test", "country": "Bénin"}
    resp = APIClient().post(f"{API}/auth/register", {**payload, "password": "12345678"}, format="json")
    assert resp.status_code == 400
    assert COMMON in resp.data["password"] and DIGITS in resp.data["password"]

    resp = APIClient().post(f"{API}/auth/register", {**payload, "password": "koffiagbodjan"}, format="json")
    assert resp.status_code == 400 and SIMILAR in resp.data["password"]

    # Les erreurs des autres champs et celles du mot de passe arrivent ensemble.
    resp = APIClient().post(f"{API}/auth/register", {**payload, "country": "", "password": "azerty123"},
                            format="json")
    assert resp.status_code == 400 and "country" in resp.data and COMMON in resp.data["password"]

    ok = APIClient().post(f"{API}/auth/register", {**payload, "password": "Cantique-de-Moise-7"}, format="json")
    assert ok.status_code == 201
    assert not User.objects.filter(email=payload["email"]).exclude(pk=ok.data["id"]).exists()


def test_change_and_reset_apply_password_rules(roles):
    user = _user("awa@acathecpa.test", roles["student"])
    client = APIClient()
    client.force_authenticate(user)
    resp = client.post(f"{API}/auth/change-password",
                       {"current_password": "Password123!", "new_password": "password"}, format="json")
    assert resp.status_code == 400 and resp.data["new_password"] == [COMMON]
    user.refresh_from_db()
    assert user.check_password("Password123!")

    token = _reset_link(user.email)
    resp = APIClient().post(f"{API}/auth/reset-password", {"token": token, "new_password": "98765432"},
                            format="json")
    assert resp.status_code == 400 and DIGITS in resp.data["new_password"]
    # Le lien reste valable : la personne peut choisir un autre mot de passe.
    resp = APIClient().post(f"{API}/auth/reset-password", {"token": token, "new_password": "Nouveau-Mot-2026"},
                            format="json")
    assert resp.status_code == 200


def test_invitation_first_password_follows_the_rules_and_sends_no_changed_email(roles):
    admin = _user("admin@acathecpa.test", roles["admin"])
    client = APIClient()
    client.force_authenticate(admin)
    resp = client.post(f"{API}/auth/register", {
        "email": "nouveau@acathecpa.test", "name": "Ruth Mensah", "role": "professor",
    }, format="json")
    assert resp.status_code == 201
    token = _token_from(mail.outbox[-1].body)
    sent_before = len(mail.outbox)

    weak = APIClient().post(f"{API}/auth/reset-password", {"token": token, "new_password": "ruthmensah"},
                            format="json")
    assert weak.status_code == 400 and SIMILAR in weak.data["new_password"]

    ok = APIClient().post(f"{API}/auth/reset-password", {"token": token, "new_password": "Psaume-23-Berger"},
                          format="json")
    assert ok.status_code == 200
    # Premier mot de passe : pas d'email « mot de passe modifié ».
    assert len(mail.outbox) == sent_before
    assert _login("nouveau@acathecpa.test", "Psaume-23-Berger").status_code == 200


def test_reset_of_an_existing_password_still_sends_the_changed_email(roles):
    user = _user("awa@acathecpa.test", roles["student"])
    token = _reset_link(user.email)
    APIClient().post(f"{API}/auth/reset-password", {"token": token, "new_password": "Nouveau-Mot-2026"},
                     format="json")
    assert mail.outbox[-1].subject == "Votre mot de passe ACATHECPA a été modifié"


# --------------------------------------------------------------------------- #
# 15. Une réinitialisation réussie lève le blocage de connexion du compte
# --------------------------------------------------------------------------- #
def test_successful_reset_lifts_the_login_block_from_every_address(roles):
    user = _user("awa@acathecpa.test", roles["student"], phone="+22990000001")
    for _ in range(5):
        _login(user.email, "mauvais", ip="10.0.0.1")
    for _ in range(5):
        _login("+229 90 00 00 01", "mauvais", ip="10.0.0.2")
    assert _login(user.email, "Password123!", ip="10.0.0.1").status_code == 429
    assert _login("22990000001", "Password123!", ip="10.0.0.2").status_code == 429

    token = _reset_link(user.email)
    assert APIClient().post(f"{API}/auth/reset-password", {"token": token, "new_password": "Nouveau-Mot-2026"},
                            format="json").status_code == 200

    assert _login(user.email, "Nouveau-Mot-2026", ip="10.0.0.1").status_code == 200
    assert _login("+22990000001", "Nouveau-Mot-2026", ip="10.0.0.2").status_code == 200
    # Le compteur repart de zéro : 5 nouveaux échecs bloquent de nouveau.
    for _ in range(5):
        _login(user.email, "mauvais", ip="10.0.0.1")
    assert _login(user.email, "Nouveau-Mot-2026", ip="10.0.0.1").status_code == 429


def test_forgot_password_request_alone_does_not_lift_the_block(roles):
    user = _user("awa@acathecpa.test", roles["student"])
    for _ in range(5):
        _login(user.email, "mauvais")
    APIClient().post(f"{API}/auth/forgot-password", {"email": user.email}, format="json")
    assert _login(user.email).status_code == 429


# --------------------------------------------------------------------------- #
# Relecture de sécurité M2 : blocage des connexions
# --------------------------------------------------------------------------- #
BLOCKED = "Trop de tentatives de connexion. Réessayez dans 15 minutes ou utilisez « Mot de passe oublié »."


def test_login_limit_per_account_from_every_address(roles):
    user = _user("awa@acathecpa.test", roles["student"])
    # 3 adresses × 4 échecs : aucune n'atteint sa limite (5), le compte en est à 12.
    for ip in ("10.0.1.1", "10.0.1.2", "10.0.1.3"):
        for _ in range(4):
            assert _login(user.email, "mauvais", ip=ip).status_code == 401
    assert _login(user.email, "mauvais", ip="10.0.1.4").status_code == 401
    assert _login(user.email, "mauvais", ip="10.0.1.5").status_code == 401
    assert _login(user.email, "mauvais", ip="10.0.1.6").status_code == 401   # 15e échec
    blocked = _login(user.email, ip="10.0.1.7")                               # bon mot de passe
    assert blocked.status_code == 429 and blocked.data["detail"] == BLOCKED
    # Les autres comptes ne sont pas touchés.
    other = _user("eli@acathecpa.test", roles["student"])
    assert _login(other.email, ip="10.0.1.7").status_code == 200

    token = _reset_link(user.email)
    assert APIClient().post(f"{API}/auth/reset-password", {"token": token, "new_password": "Nouveau-Mot-2026"},
                            format="json").status_code == 200
    assert _login(user.email, "Nouveau-Mot-2026", ip="10.0.1.8").status_code == 200


def test_ipv6_addresses_count_per_64_block():
    factory = RequestFactory()

    def ip(addr):
        return throttle.client_ip(factory.get("/", REMOTE_ADDR=addr))

    assert ip("2001:db8:1:2::a") == ip("2001:db8:1:2:ffff:1:2:3") == "2001:db8:1:2::/64"
    assert ip("2001:db8:1:3::a") != ip("2001:db8:1:2::a")
    assert ip("::ffff:192.0.2.7") == "192.0.2.7"
    assert ip("192.0.2.7") == "192.0.2.7"
    assert ip("") == "unknown"


def test_ipv6_rotation_inside_a_64_block_does_not_reset_the_limit(roles):
    user = _user("awa@acathecpa.test", roles["student"])
    for i in range(5):
        assert _login(user.email, "mauvais", ip=f"2001:db8:1:2::{i + 1}").status_code == 401
    assert _login(user.email, ip="2001:db8:1:2::99").status_code == 429
    assert _login(user.email, ip="2001:db8:1:3::1").status_code == 200   # autre /64


def test_reset_also_lifts_the_address_block_for_this_account(roles):
    user = _user("awa@acathecpa.test", roles["student"])
    other = _user("eli@acathecpa.test", roles["student"])
    for i in range(throttle.LOGIN_MAX_PER_IP):
        _login(f"inconnu{i}@acathecpa.test", "x", ip="10.0.2.1")
    assert _login(user.email, ip="10.0.2.1").data["detail"] == BLOCKED

    token = _reset_link(user.email)
    assert APIClient().post(f"{API}/auth/reset-password", {"token": token, "new_password": "Nouveau-Mot-2026"},
                            format="json").status_code == 200
    assert _login(user.email, "Nouveau-Mot-2026", ip="10.0.2.1").status_code == 200
    # Le blocage de l'adresse protège toujours les autres comptes.
    assert _login(other.email, ip="10.0.2.1").status_code == 429


# --------------------------------------------------------------------------- #
# Relecture de sécurité M7 : essais du mot de passe actuel limités
# --------------------------------------------------------------------------- #
def _change(client, current, new="Nouveau-Mot-2026"):
    return client.post(f"{API}/auth/change-password", {"current_password": current, "new_password": new},
                       format="json")


def test_current_password_tries_are_limited_when_changing_it(roles):
    user = _user("awa@acathecpa.test", roles["student"])
    client = APIClient()
    client.force_authenticate(user)
    for _ in range(5):
        resp = _change(client, "mauvais")
        assert resp.status_code == 400 and resp.data["detail"] == "Le mot de passe actuel est incorrect."
    blocked = _change(client, "Password123!")   # même le bon mot de passe attend
    assert blocked.status_code == 429
    assert blocked.data["detail"] == "Trop d'essais : réessayez dans 15 minutes."
    assert blocked["Retry-After"] == "900"
    user.refresh_from_db()
    assert user.check_password("Password123!")


def test_a_correct_current_password_resets_the_tries(roles):
    user = _user("awa@acathecpa.test", roles["student"])
    client = APIClient()
    client.force_authenticate(user)
    for _ in range(4):
        _change(client, "mauvais")
    # Bon mot de passe actuel, nouveau refusé par les règles : le compteur repart de zéro.
    assert _change(client, "Password123!", new="password").status_code == 400
    for _ in range(4):
        assert _change(client, "mauvais").status_code == 400
    assert _change(client, "Password123!").status_code == 200


# --------------------------------------------------------------------------- #
# 14, 18. Cache partagé, chiffres de l'accueil
# --------------------------------------------------------------------------- #
def test_production_cache_is_shared_on_disk(monkeypatch):
    import importlib

    import config.settings as production

    monkeypatch.delenv("CACHE_DIR", raising=False)
    production = importlib.reload(production)
    cache = production.CACHES["default"]
    assert cache["BACKEND"] == "django.core.cache.backends.filebased.FileBasedCache"
    assert cache["LOCATION"] == str(production.BASE_DIR / "tmp" / "cache")

    monkeypatch.setenv("CACHE_DIR", "/var/cache/acathecpa")
    assert importlib.reload(production).CACHES["default"]["LOCATION"] == "/var/cache/acathecpa"
    monkeypatch.setenv("CACHE_DIR", "")
    assert importlib.reload(production).CACHES["default"]["LOCATION"] == str(production.BASE_DIR / "tmp" / "cache")


def test_home_page_figures_are_kept_one_minute_at_most():
    assert views_stats.CACHE_SECONDS <= 60
