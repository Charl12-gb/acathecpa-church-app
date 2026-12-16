"""
Outils communs aux tests de l'assistant IA (tests/test_ia_*.py).

Aucune requête réseau : le SDK de Claude est remplacé par FakeClaude, Pexels
par des fonctions simulées.
"""
from __future__ import annotations

import json
from datetime import timedelta
from types import SimpleNamespace

import pytest
from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.ai_assist.models import AICreditBatch, AIPlan
from apps.payments.models import Payment, PaymentStatus
from apps.permissions.models import Role

API = "/api/v1"


@pytest.fixture
def roles(db):
    call_command("seed_permissions", verbosity=0)
    return {r.name: r for r in Role.objects.all()}


def make_user(email: str, role, **extra) -> User:
    extra.setdefault("email_verified", True)
    user = User(email=email, name=extra.pop("name", "Koffi Mensah"), role=role, **extra)
    user.set_password("Password123!")
    user.save()
    return user


@pytest.fixture
def people(roles):
    return {
        "student": make_user("etudiant@ia.test", roles["student"], name="Awa Koné"),
        "professor": make_user("prof@ia.test", roles["professor"], name="Pasteur Jean Dossou"),
        "admin": make_user("admin@ia.test", roles["admin"], name="Admin Académie"),
        "super_admin": make_user("super@ia.test", roles["super_admin"], name="Super Admin"),
    }


def client_for(user) -> APIClient:
    client = APIClient()
    client.force_authenticate(user)
    return client


@pytest.fixture
def ai_on(settings):
    """Assistant configuré (clé fictive), sans simulation : Claude est remplacé par FakeClaude."""
    settings.ANTHROPIC_API_KEY = "sk-test-unit"
    settings.AI_PROVIDER = ""
    settings.AI_SIMULATION_ALLOWED = False
    settings.PEXELS_API_KEY = "pexels-test-unit"
    settings.AI_MODEL = "claude-opus-5-5"
    return settings


@pytest.fixture
def simulation(settings):
    settings.ANTHROPIC_API_KEY = ""
    settings.PEXELS_API_KEY = ""
    settings.AI_PROVIDER = "simulation"
    settings.AI_SIMULATION_ALLOWED = True
    settings.DEBUG = True
    settings.AI_SIMULATION_DELAY_SECONDS = 0
    return settings


def make_plan(**fields) -> AIPlan:
    data = {"name": "Essentiel", "description": "Trois mois", "price": 5000, "credits": 60,
            "validity_days": 90, "is_active": True, "sort_order": 1}
    data.update(fields)
    return AIPlan.objects.create(**data)


def give_credits(user, credits: int, *, days: int = 30, expires_at=None, plan=None, activated_at=None) -> AICreditBatch:
    """Un achat payé et activé (lot de crédits utilisable)."""
    plan = plan or AIPlan.objects.filter(name="Lot de test").first() or make_plan(name="Lot de test", credits=credits)
    now = timezone.now()
    payment = Payment.objects.create(
        user=user, ai_plan=plan, amount=float(plan.price), status=PaymentStatus.COMPLETED,
        completed_at=activated_at or now, provider="simulation",
    )
    return AICreditBatch.objects.create(
        user=user, plan=plan, payment=payment, plan_name=plan.name, price=plan.price,
        validity_days=days, credits_granted=credits, credits_remaining=credits,
        activated_at=activated_at or now, expires_at=expires_at or now + timedelta(days=days),
    )


# --------------------------------------------------------------------------- #
# Faux SDK de Claude
# --------------------------------------------------------------------------- #
class _FakeStream:
    def __init__(self, fake, kwargs):
        self.fake = fake
        self.kwargs = kwargs
        self.request_id = "req_test_123"

    def __enter__(self):
        if self.fake.raise_on_enter is not None:
            raise self.fake.raise_on_enter
        if self.fake.during_call is not None:
            self.fake.during_call()
        return self

    def __exit__(self, *exc):
        return False

    def __iter__(self):
        yield SimpleNamespace(type="message_start")

    def get_final_message(self):
        text = self.fake.text if self.fake.text is not None else json.dumps(self.fake.data, ensure_ascii=False)
        return SimpleNamespace(
            stop_reason=self.fake.stop_reason,
            stop_details=SimpleNamespace(category="bio") if self.fake.stop_reason == "refusal" else None,
            content=[SimpleNamespace(type="text", text=text)] if self.fake.stop_reason != "refusal" else [],
            model=self.fake.served_model,
            usage=SimpleNamespace(input_tokens=1200, output_tokens=800, cache_read_input_tokens=1000,
                                  cache_creation_input_tokens=0),
        )


class FakeClaude:
    """Remplace anthropic.Anthropic : enregistre les appels, répond ce qu'on lui dit."""

    def __init__(self, monkeypatch):
        import anthropic

        self.calls: list[dict] = []
        self.client_kwargs: list[dict] = []
        self.data: dict = {}
        self.text: str | None = None
        self.stop_reason = "end_turn"
        self.served_model = "claude-opus-5-5"
        self.raise_on_enter = None
        self.during_call = None
        fake = self

        class _Messages:
            def stream(self, **kwargs):
                fake.calls.append(kwargs)
                return _FakeStream(fake, kwargs)

        class _Client:
            def __init__(self, **kwargs):
                fake.client_kwargs.append(kwargs)
                self.beta = SimpleNamespace(messages=_Messages())

        monkeypatch.setattr(anthropic, "Anthropic", _Client)


@pytest.fixture
def fake_claude(monkeypatch):
    return FakeClaude(monkeypatch)


def api_error(kind: str):
    """Erreurs du SDK, construites comme le SDK le ferait."""
    import anthropic
    import httpx2

    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    if kind == "connection":
        return anthropic.APIConnectionError(request=request)
    if kind == "timeout":
        return anthropic.APITimeoutError(request=request)
    status = {"auth": 401, "rate": 429, "overloaded": 529, "server": 500, "bad_request": 400}[kind]
    response = httpx2.Response(status, request=request, headers={"request-id": "req_err_1"})
    cls = {
        "auth": anthropic.AuthenticationError, "rate": anthropic.RateLimitError,
        "overloaded": anthropic.InternalServerError, "server": anthropic.InternalServerError,
        "bad_request": anthropic.BadRequestError,
    }[kind]
    return cls("erreur", response=response, body=None)


LESSON_INPUT = {
    "course": {"title": "Les Évangiles synoptiques", "level": "beginner"},
    "section_title": "Fondements",
    "lesson_title": "Le problème synoptique",
    "other_lessons": ["Marc", "Luc"],
}


def generate(client, action: str, payload: dict):
    return client.post(f"{API}/ai/generate", {"action": action, "input": payload}, format="json")
