"""
Assistant IA : droits, disponibilité et simulation.

- use_ai_assistant : professeur, administrateur, super administrateur ;
- manage_ai_settings : administrateur, super administrateur ;
- sans clé de Claude : « pas encore disponible », rien ne se vend ;
- la simulation est refusée dès que DEBUG est faux.
"""
from __future__ import annotations

import runpy
from pathlib import Path

import pytest
from rest_framework.test import APIClient

from apps.ai_assist import credits as ai_credits
from apps.permissions.models import Permission, RolePermission, UserPermission, UserPermissionType
from apps.permissions.permissions import check_permission
from tests.ia_support import (  # noqa: F401 (fixtures)
    API, ai_on, client_for, fake_claude, generate, give_credits, make_plan, people, roles, simulation,
)

USER_ROUTES = [
    ("get", "/ai/account"), ("get", "/ai/plans"), ("get", "/ai/usage"),
    ("post", "/ai/generate"), ("get", "/ai/photos/search?q=bible"), ("post", "/ai/photos/import"),
]
ADMIN_ROUTES = [
    ("get", "/ai/admin/plans"), ("post", "/ai/admin/plans"), ("patch", "/ai/admin/plans/1"),
    ("delete", "/ai/admin/plans/1"), ("get", "/ai/admin/costs"), ("put", "/ai/admin/costs"),
    ("get", "/ai/admin/stats"),
]


def _call(client, method, path):
    return getattr(client, method)(f"{API}{path}", {}, format="json") if method != "get" \
        else client.get(f"{API}{path}")


@pytest.mark.parametrize("method,path", USER_ROUTES + ADMIN_ROUTES)
def test_anonymous_gets_401(db, method, path):
    assert _call(APIClient(), method, path).status_code == 401


@pytest.mark.parametrize("method,path", USER_ROUTES + ADMIN_ROUTES)
def test_student_gets_403_everywhere(people, ai_on, method, path):
    resp = _call(client_for(people["student"]), method, path)
    assert resp.status_code == 403
    assert resp.data["code"] == "FORBIDDEN"


@pytest.mark.parametrize("method,path", ADMIN_ROUTES)
def test_professor_gets_403_on_administration(people, ai_on, method, path):
    resp = _call(client_for(people["professor"]), method, path)
    assert resp.status_code == 403
    assert resp.data == {"detail": "Vous n'avez pas le droit de gérer l'assistant IA.", "code": "FORBIDDEN"}


def test_roles_have_the_right_permissions(people):
    assert check_permission(people["professor"], "use_ai_assistant")
    assert not check_permission(people["professor"], "manage_ai_settings")
    assert check_permission(people["admin"], "use_ai_assistant")
    assert check_permission(people["admin"], "manage_ai_settings")
    assert check_permission(people["super_admin"], "manage_ai_settings")
    assert not check_permission(people["student"], "use_ai_assistant")
    perms = {p.permission: p for p in Permission.objects.filter(permission__in=["use_ai_assistant", "manage_ai_settings"])}
    assert perms["use_ai_assistant"].title == "Utiliser l'assistant IA"
    assert perms["manage_ai_settings"].title == "Gérer l'assistant IA : abonnements et coûts"
    assert perms["use_ai_assistant"].category == "Assistant IA"
    granted = set(RolePermission.objects.filter(permission__permission="use_ai_assistant")
                  .values_list("role__name", flat=True))
    assert granted == {"professor", "admin", "super_admin"}


def test_a_professor_whose_permission_is_removed_is_refused(people, ai_on):
    prof = people["professor"]
    UserPermission.objects.create(
        user=prof, permission=Permission.objects.get(permission="use_ai_assistant"), type=UserPermissionType.REMOVE,
    )
    assert client_for(prof).get(f"{API}/ai/account").status_code == 403


def test_professor_and_admin_reach_the_account(people, ai_on):
    for who in ("professor", "admin", "super_admin"):
        resp = client_for(people[who]).get(f"{API}/ai/account")
        assert resp.status_code == 200
        assert resp.data["configured"] is True and resp.data["balance"] == 0


# --------------------------------------------------------------------------- #
# Pas de clé : pas encore disponible, rien ne se vend
# --------------------------------------------------------------------------- #
@pytest.fixture
def ai_off(settings):
    settings.ANTHROPIC_API_KEY = ""
    settings.PEXELS_API_KEY = ""
    settings.AI_PROVIDER = ""
    settings.AI_SIMULATION_ALLOWED = False


def test_without_key_the_assistant_is_not_available(people, ai_off, fake_claude):
    prof = client_for(people["professor"])
    give_credits(people["professor"], 10)
    account = prof.get(f"{API}/ai/account").data
    assert account["configured"] is False and account["photos_configured"] is False

    resp = generate(prof, "article", {"topic": "La prière"})
    assert resp.status_code == 503
    assert resp.data == {
        "detail": "L'assistant IA n'est pas encore disponible. Réessayez plus tard.", "code": "AI_NOT_CONFIGURED",
    }
    assert fake_claude.calls == []

    resp = prof.get(f"{API}/ai/photos/search?q=bible")
    assert resp.status_code == 503 and resp.data["code"] == "PHOTOS_NOT_CONFIGURED"
    assert resp.data["detail"] == "La recherche de photos n'est pas encore disponible."


def test_without_key_no_plan_is_sold(people, ai_off):
    plan = make_plan()
    resp = client_for(people["professor"]).post(
        f"{API}/payments/", {"ai_plan_id": plan.id, "payment_method": "mobile_money"}, format="json",
    )
    assert resp.status_code == 503 and resp.data["code"] == "AI_NOT_CONFIGURED"


# --------------------------------------------------------------------------- #
# Simulation : développement seulement
# --------------------------------------------------------------------------- #
def test_simulation_is_refused_when_debug_is_false(settings):
    settings.AI_PROVIDER = "simulation"
    settings.AI_SIMULATION_ALLOWED = True
    settings.ANTHROPIC_API_KEY = ""
    settings.DEBUG = False
    assert ai_credits.simulation_enabled() is False
    assert ai_credits.is_configured() is False
    settings.DEBUG = True
    assert ai_credits.simulation_enabled() is True


def test_settings_ignore_simulation_in_production(monkeypatch):
    path = Path(__file__).resolve().parent.parent / "config" / "settings.py"
    monkeypatch.setenv("DJANGO_DEBUG", "False")
    monkeypatch.setenv("AI_PROVIDER", "simulation")
    with pytest.warns(UserWarning, match="AI_PROVIDER=simulation est ignoré"):
        values = runpy.run_path(str(path))
    assert values["AI_PROVIDER"] == "" and values["AI_SIMULATION_ALLOWED"] is False

    monkeypatch.setenv("DJANGO_DEBUG", "True")
    values = runpy.run_path(str(path))
    assert values["AI_PROVIDER"] == "simulation" and values["AI_SIMULATION_ALLOWED"] is True
    monkeypatch.setenv("AI_MODEL", "")
    assert runpy.run_path(str(path))["AI_MODEL"] == "claude-opus-5-5"


def test_simulation_answers_without_calling_claude(people, simulation, fake_claude):
    give_credits(people["professor"], 10)
    resp = generate(client_for(people["professor"]), "course_plan",
                    {"topic": "Les Évangiles synoptiques", "sections_count": 5, "lessons_per_section": 2})
    assert resp.status_code == 200, resp.data
    plan = resp.data["result"]
    assert len(plan["sections"]) == 5 and all(len(s["lessons"]) == 2 for s in plan["sections"])
    assert fake_claude.calls == [] and fake_claude.client_kwargs == []
    assert resp.data["credits_spent"] == 3 and resp.data["balance"] == 7
