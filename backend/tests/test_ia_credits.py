"""
Crédits de l'assistant IA : solde, expiration, ordre de consommation, débit
avant l'appel et remboursement en cas d'échec.
"""
from __future__ import annotations

from datetime import timedelta

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.ai_assist import claude
from apps.ai_assist import credits as ai_credits
from apps.ai_assist.models import AIActionCost, AICreditBatch, AIUsage, AIUsageStatus
from tests.ia_support import (  # noqa: F401 (fixtures)
    API, LESSON_INPUT, ai_on, api_error, client_for, fake_claude, generate, give_credits, make_user, people,
    roles,
)

LESSON_RESULT = {"content_body": "<h2>Introduction</h2><p>Texte de la leçon.</p>", "duration": "20 min"}


@pytest.fixture
def prof(people):
    return people["professor"]


def test_balance_counts_only_active_unexpired_batches(prof, ai_on):
    now = timezone.now()
    give_credits(prof, 10, expires_at=now + timedelta(days=5))
    give_credits(prof, 7, expires_at=now - timedelta(seconds=1))   # expiré : perdu
    pending = give_credits(prof, 50)
    pending.activated_at = None                                      # paiement pas encore réussi
    pending.save()
    assert ai_credits.balance(prof.id) == 10

    account = client_for(prof).get(f"{API}/ai/account").data
    assert account["balance"] == 10
    assert account["next_expiry"]["credits"] == 10
    assert [b["expired"] for b in account["batches"]].count(True) == 1
    assert len(account["batches"]) == 2  # le lot non payé n'apparaît pas
    assert account["costs"]["course_plan"] == 3
    assert {a["action"]: a["label"] for a in account["actions"]}["cover_photo"] == "Photo libre importée"


def test_credits_expiring_first_are_used_first(prof, ai_on, fake_claude):
    now = timezone.now()
    late = give_credits(prof, 10, expires_at=now + timedelta(days=60))
    soon = give_credits(prof, 1, expires_at=now + timedelta(days=2))
    fake_claude.data = LESSON_RESULT
    resp = generate(client_for(prof), "course_lesson", LESSON_INPUT)  # 2 crédits
    assert resp.status_code == 200, resp.data
    assert resp.data["credits_spent"] == 2 and resp.data["balance"] == 9
    soon.refresh_from_db()
    late.refresh_from_db()
    assert soon.credits_remaining == 0 and late.credits_remaining == 9
    usage = AIUsage.objects.get()
    assert usage.allocations == [{"batch": soon.id, "credits": 1}, {"batch": late.id, "credits": 1}]


def test_insufficient_credits_is_402_without_calling_claude(prof, ai_on, fake_claude):
    give_credits(prof, 1)
    resp = generate(client_for(prof), "course_plan", {"topic": "Les Psaumes"})
    assert resp.status_code == 402
    assert resp.data == {
        "detail": "Il vous faut 3 crédits, il vous en reste 1. Achetez un abonnement IA pour continuer.",
        "code": "INSUFFICIENT_CREDITS", "needed": 3, "balance": 1,
    }
    assert fake_claude.calls == [] and not AIUsage.objects.exists()


def test_no_credit_at_all(prof, ai_on, fake_claude):
    resp = generate(client_for(prof), "field_edit", {
        "field": {"label": "Titre", "format": "text", "value": "Les psaumes"},
        "instruction": "Corrige", "context": {"kind": "course"},
    })
    assert resp.status_code == 402
    assert resp.data["detail"] == (
        "Il vous faut 1 crédit, il ne vous en reste aucun. Achetez un abonnement IA pour continuer."
    )


def test_success_records_tokens_and_cost(prof, ai_on, fake_claude):
    give_credits(prof, 5)
    fake_claude.data = LESSON_RESULT
    assert generate(client_for(prof), "course_lesson", LESSON_INPUT).status_code == 200
    usage = AIUsage.objects.get()
    assert usage.status == AIUsageStatus.SUCCEEDED and usage.credits == 2
    assert usage.input_tokens == 1200 and usage.output_tokens == 800 and usage.cache_read_tokens == 1000
    # 1200 × 4 $ + 800 × 20 $ + 1000 × 0,20 $ par million de jetons
    assert float(usage.estimated_cost_usd) == pytest.approx(0.021)
    assert usage.model == "claude-opus-5-5" and usage.request_id == "req_test_123"
    assert usage.target_label == "Les Évangiles synoptiques — Le problème synoptique"


@pytest.mark.parametrize("setup,status,code", [
    (lambda f: setattr(f, "stop_reason", "refusal"), 422, "AI_REFUSED"),
    (lambda f: setattr(f, "stop_reason", "max_tokens"), 502, "AI_FAILED"),
    (lambda f: setattr(f, "text", "pas du JSON"), 502, "AI_FAILED"),
    (lambda f: setattr(f, "text", "[1, 2]"), 502, "AI_FAILED"),
    (lambda f: setattr(f, "data", {"content_body": "<p> </p>", "duration": "5 min"}), 502, "AI_FAILED"),
    (lambda f: setattr(f, "raise_on_enter", api_error("connection")), 503, "AI_UNAVAILABLE"),
    (lambda f: setattr(f, "raise_on_enter", api_error("timeout")), 503, "AI_UNAVAILABLE"),
    (lambda f: setattr(f, "raise_on_enter", api_error("rate")), 503, "AI_UNAVAILABLE"),
    (lambda f: setattr(f, "raise_on_enter", api_error("overloaded")), 503, "AI_UNAVAILABLE"),
    (lambda f: setattr(f, "raise_on_enter", api_error("server")), 503, "AI_UNAVAILABLE"),
    (lambda f: setattr(f, "raise_on_enter", api_error("auth")), 503, "AI_NOT_CONFIGURED"),
    (lambda f: setattr(f, "raise_on_enter", api_error("bad_request")), 502, "AI_FAILED"),
    (lambda f: setattr(f, "raise_on_enter", RuntimeError("bug")), 502, "AI_FAILED"),
])
def test_failures_give_the_credits_back(prof, ai_on, fake_claude, setup, status, code):
    batch = give_credits(prof, 5)
    fake_claude.data = LESSON_RESULT
    setup(fake_claude)
    resp = generate(client_for(prof), "course_lesson", LESSON_INPUT)
    assert resp.status_code == status and resp.data["code"] == code
    assert "Aucun crédit n'a été débité" in resp.data["detail"] or code == "AI_NOT_CONFIGURED"
    batch.refresh_from_db()
    assert batch.credits_remaining == 5
    usage = AIUsage.objects.get()
    assert usage.status == AIUsageStatus.REFUNDED and usage.error_code == code


def test_failure_messages(prof, ai_on, fake_claude):
    give_credits(prof, 5)
    client = client_for(prof)
    fake_claude.stop_reason = "refusal"
    assert generate(client, "course_lesson", LESSON_INPUT).data["detail"] == (
        "Claude n'a pas pu traiter cette demande. Aucun crédit n'a été débité."
    )
    fake_claude.stop_reason = "max_tokens"
    assert generate(client, "course_lesson", LESSON_INPUT).data["detail"] == (
        "Claude n'a pas répondu correctement. Aucun crédit n'a été débité. Réessayez."
    )
    fake_claude.stop_reason = "end_turn"
    fake_claude.raise_on_enter = api_error("connection")
    assert generate(client, "course_lesson", LESSON_INPUT).data["detail"] == (
        "Le service de rédaction ne répond pas pour le moment. Aucun crédit n'a été débité. "
        "Réessayez dans quelques minutes."
    )


def test_too_long_call_is_cut_and_refunded(prof, ai_on, fake_claude, monkeypatch):
    batch = give_credits(prof, 5)
    fake_claude.data = LESSON_RESULT
    monkeypatch.setattr(claude, "REQUEST_TIMEOUT_SECONDS", -1)
    resp = generate(client_for(prof), "course_lesson", LESSON_INPUT)
    assert resp.status_code == 503 and resp.data["code"] == "AI_UNAVAILABLE"
    batch.refresh_from_db()
    assert batch.credits_remaining == 5


def test_wrong_number_of_lessons_is_a_failure(prof, ai_on, fake_claude):
    batch = give_credits(prof, 5)
    fake_claude.data = {"section": {"title": "S", "text_content": "", "lessons": [
        {"title": "L1", "content_body": "<p>a</p>"},
    ]}}
    resp = generate(client_for(prof), "section_edit", {
        "course": {"title": "Cours"}, "instruction": "Simplifie",
        "section": {"title": "S", "lessons": [{"title": "L1", "content_body": "<p>a</p>"},
                                              {"title": "L2", "content_body": "<p>b</p>"}]},
    })
    assert resp.status_code == 502 and resp.data["code"] == "AI_FAILED"
    batch.refresh_from_db()
    assert batch.credits_remaining == 5


def test_two_simultaneous_requests_never_go_below_zero(prof, ai_on, fake_claude):
    """Pendant que Claude rédige la première demande, la seconde trouve le solde déjà débité."""
    batch = give_credits(prof, 3)
    fake_claude.data = LESSON_RESULT
    second = {}

    def second_request():
        fake_claude.during_call = None
        second["resp"] = generate(client_for(prof), "course_lesson", LESSON_INPUT)

    fake_claude.during_call = second_request
    first = generate(client_for(prof), "course_lesson", LESSON_INPUT)
    assert first.status_code == 200
    assert second["resp"].status_code == 402 and second["resp"].data["balance"] == 1
    batch.refresh_from_db()
    assert batch.credits_remaining == 1
    assert len(fake_claude.calls) == 1


def test_debit_never_goes_below_zero_even_from_a_stale_read(prof, ai_on):
    batch = give_credits(prof, 2)
    ai_credits.debit(prof, "course_lesson")
    with pytest.raises(ai_credits.InsufficientCredits):
        ai_credits.debit(prof, "course_lesson")
    batch.refresh_from_db()
    assert batch.credits_remaining == 0
    # La base elle-même refuse un solde négatif.
    with pytest.raises(IntegrityError), transaction.atomic():
        AICreditBatch.objects.filter(pk=batch.pk).update(credits_remaining=-1)


def test_refund_happens_once(prof, ai_on):
    batch = give_credits(prof, 5)
    usage = ai_credits.debit(prof, "course_plan")
    ai_credits.refund(usage, "AI_FAILED")
    ai_credits.refund(usage, "AI_FAILED")
    batch.refresh_from_db()
    assert batch.credits_remaining == 5


def test_interrupted_requests_are_refunded_later(prof, ai_on):
    batch = give_credits(prof, 5)
    usage = ai_credits.debit(prof, "course_plan")
    AIUsage.objects.filter(pk=usage.pk).update(created_at=timezone.now() - timedelta(minutes=20))
    assert client_for(prof).get(f"{API}/ai/account").data["balance"] == 5
    usage.refresh_from_db()
    assert usage.status == AIUsageStatus.REFUNDED and usage.error_code == "INTERRUPTED"
    batch.refresh_from_db()
    assert batch.credits_remaining == 5


def test_admin_cost_applies_to_the_debit(prof, ai_on, fake_claude):
    give_credits(prof, 10)
    AIActionCost.objects.create(action="course_lesson", credits=5)
    fake_claude.data = LESSON_RESULT
    resp = generate(client_for(prof), "course_lesson", LESSON_INPUT)
    assert resp.data["credits_spent"] == 5 and resp.data["balance"] == 5


def test_usage_history_lists_finished_requests(prof, ai_on, fake_claude):
    give_credits(prof, 50)
    client = client_for(prof)
    fake_claude.data = LESSON_RESULT
    generate(client, "course_lesson", LESSON_INPUT)
    fake_claude.stop_reason = "refusal"
    generate(client, "course_lesson", LESSON_INPUT)
    ai_credits.debit(prof, "article")  # en cours : pas listée
    data = client.get(f"{API}/ai/usage").data
    assert data["count"] == 2
    refused, done = data["results"]
    assert refused["status"] == "refunded" and refused["status_label"] == "Échouée, crédits rendus"
    assert done["status"] == "succeeded" and done["status_label"] == "Réussie"
    assert done["action_label"] == "Rédaction d'une leçon" and done["credits"] == 2
    assert done["target_label"] == "Les Évangiles synoptiques — Le problème synoptique"
    # Personne d'autre ne voit cet historique.
    other = make_user("autre-prof@ia.test", prof.role)
    assert client_for(other).get(f"{API}/ai/usage").data == {"count": 0, "results": []}


def test_usage_is_paginated_by_20(prof, ai_on):
    give_credits(prof, 100)
    for _ in range(25):
        usage = ai_credits.debit(prof, "field_edit")
        ai_credits.succeed(usage)
    client = client_for(prof)
    assert len(client.get(f"{API}/ai/usage").data["results"]) == 20
    page2 = client.get(f"{API}/ai/usage?page=2").data
    assert page2["count"] == 25 and len(page2["results"]) == 5
    assert client.get(f"{API}/ai/usage?page=abc").status_code == 200


def test_generation_rate_limit(prof, ai_on, fake_claude, monkeypatch):
    from apps.ai_assist import views

    monkeypatch.setattr(views, "GENERATE_MAX_PER_HOUR", 2)
    give_credits(prof, 50)
    fake_claude.data = LESSON_RESULT
    client = client_for(prof)
    assert generate(client, "course_lesson", LESSON_INPUT).status_code == 200
    assert generate(client, "course_lesson", LESSON_INPUT).status_code == 200
    resp = generate(client, "course_lesson", LESSON_INPUT)
    assert resp.status_code == 429 and resp.data["code"] == "TOO_MANY_REQUESTS"
    assert resp.data["detail"].startswith("Vous avez fait beaucoup de demandes en peu de temps. Réessayez dans ")
    assert int(resp["Retry-After"]) > 0
    assert len(fake_claude.calls) == 2
