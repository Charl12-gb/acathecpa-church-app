"""
Administration de l'assistant IA : abonnements, coûts des actions (au moins
1 crédit), statistiques, journal d'activité.
"""
from __future__ import annotations

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.ai_assist import credits as ai_credits
from apps.ai_assist.models import AIActionCost, AIPlan
from apps.audit.models import AuditLog
from apps.payments.models import Payment, PaymentStatus
from tests.ia_support import API, ai_on, client_for, give_credits, make_plan, people, roles  # noqa: F401

PLAN = {"name": "Découverte", "description": "Pour essayer", "price": 2000, "credits": 20, "validity_days": 30}


@pytest.fixture
def admin(people):
    return client_for(people["admin"])


def test_create_list_update_plan_with_audit(admin, people, ai_on):
    resp = admin.post(f"{API}/ai/admin/plans", PLAN, format="json")
    assert resp.status_code == 201, resp.data
    plan_id = resp.data["id"]
    assert resp.data["is_active"] is True and resp.data["purchases_count"] == 0
    log = AuditLog.objects.get(action="ai.plan_created")
    assert log.target_label == "Découverte" and log.actor == people["admin"]
    assert log.get_action_display() == "Abonnement IA créé"

    resp = admin.patch(f"{API}/ai/admin/plans/{plan_id}", {"price": 2500, "is_active": False}, format="json")
    assert resp.status_code == 200 and resp.data["price"] == 2500 and resp.data["is_active"] is False
    log = AuditLog.objects.get(action="ai.plan_updated")
    assert log.details["fields"] == ["Prix", "Proposé à l'achat"]
    # Rien de changé : rien de noté.
    admin.patch(f"{API}/ai/admin/plans/{plan_id}", {"price": 2500}, format="json")
    assert AuditLog.objects.filter(action="ai.plan_updated").count() == 1

    # L'administration voit tous les abonnements ; la vente seulement les actifs.
    make_plan(name="Pro", price=12000, credits=160, validity_days=180, sort_order=3)
    assert [p["name"] for p in admin.get(f"{API}/ai/admin/plans").data] == ["Découverte", "Pro"]
    public = client_for(people["professor"]).get(f"{API}/ai/plans").data
    assert [p["name"] for p in public] == ["Pro"]
    assert set(public[0]) == {"id", "name", "description", "price", "credits", "validity_days"}


@pytest.mark.parametrize("field,value,message", [
    ("name", "", "Indiquez le nom de l'abonnement."),
    ("name", "   ", "Indiquez le nom de l'abonnement."),
    ("name", "x" * 101, "Le nom ne doit pas dépasser 100 caractères."),
    ("description", "x" * 501, "La description ne doit pas dépasser 500 caractères."),
    ("price", 99, "Le prix doit être un nombre entier entre 100 et 10 000 000 FCFA."),
    ("price", 10_000_001, "Le prix doit être un nombre entier entre 100 et 10 000 000 FCFA."),
    ("price", "abc", "Le prix doit être un nombre entier entre 100 et 10 000 000 FCFA."),
    ("credits", 0, "Le nombre de crédits doit être compris entre 1 et 100 000."),
    ("credits", 100_001, "Le nombre de crédits doit être compris entre 1 et 100 000."),
    ("validity_days", 0, "La durée doit être comprise entre 1 et 730 jours."),
    ("validity_days", 731, "La durée doit être comprise entre 1 et 730 jours."),
])
def test_plan_validation(admin, ai_on, field, value, message):
    resp = admin.post(f"{API}/ai/admin/plans", {**PLAN, field: value}, format="json")
    assert resp.status_code == 400
    assert resp.data[field] == [message]
    assert not AIPlan.objects.exists()


def test_missing_required_fields(admin, ai_on):
    resp = admin.post(f"{API}/ai/admin/plans", {}, format="json")
    assert resp.status_code == 400
    assert set(resp.data) == {"name", "price", "credits", "validity_days"}


def test_delete_plan(admin, people, ai_on):
    plan = make_plan()
    assert admin.delete(f"{API}/ai/admin/plans/{plan.id}").status_code == 204
    assert not AIPlan.objects.filter(pk=plan.id).exists()
    assert AuditLog.objects.filter(action="ai.plan_deleted", target_label="Essentiel").exists()
    resp = admin.delete(f"{API}/ai/admin/plans/{plan.id}")
    assert resp.status_code == 404 and resp.data["code"] == "PLAN_NOT_FOUND"


def test_a_purchased_plan_cannot_be_deleted(admin, people, ai_on):
    plan = make_plan()
    Payment.objects.create(user=people["professor"], ai_plan=plan, amount=5000, status=PaymentStatus.FAILED)
    resp = admin.delete(f"{API}/ai/admin/plans/{plan.id}")
    assert resp.status_code == 409
    assert resp.data == {"detail": "Cet abonnement a déjà été acheté : désactivez-le plutôt.",
                         "code": "PLAN_PURCHASED"}
    assert AIPlan.objects.filter(pk=plan.id).exists()


def test_purchases_count(admin, people, ai_on):
    plan = make_plan()
    for status in (PaymentStatus.COMPLETED, PaymentStatus.COMPLETED, PaymentStatus.PENDING):
        Payment.objects.create(user=people["professor"], ai_plan=plan, amount=5000, status=status)
    assert admin.get(f"{API}/ai/admin/plans").data[0]["purchases_count"] == 2
    assert admin.get(f"{API}/ai/admin/plans/{plan.id}").data["purchases_count"] == 2


def test_super_admin_manages_too(people, ai_on):
    assert client_for(people["super_admin"]).post(f"{API}/ai/admin/plans", PLAN, format="json").status_code == 201


# --------------------------------------------------------------------------- #
# Coûts des actions
# --------------------------------------------------------------------------- #
def test_costs_default_list(admin, ai_on):
    data = admin.get(f"{API}/ai/admin/costs").data
    assert data == [
        {"action": "course_plan", "label": "Plan d'un cours", "credits": 3},
        {"action": "course_lesson", "label": "Rédaction d'une leçon", "credits": 2},
        {"action": "course_quiz", "label": "Questions de quiz", "credits": 2},
        {"action": "section_edit", "label": "Modification d'une section", "credits": 2},
        {"action": "article", "label": "Rédaction d'un article", "credits": 3},
        {"action": "field_edit", "label": "Modification d'un champ", "credits": 1},
        {"action": "cover_photo", "label": "Photo libre importée", "credits": 1},
    ]


@pytest.mark.parametrize("value", [0, -1, 1001, "abc", 1.5, True, None])
def test_cost_is_at_least_one_credit(admin, ai_on, value):
    resp = admin.put(f"{API}/ai/admin/costs", {"costs": {"course_plan": value}}, format="json")
    assert resp.status_code == 400
    assert resp.data["costs.course_plan"] == ["Chaque coût doit être un nombre entier de crédits entre 1 et 1 000."]
    assert ai_credits.cost_of("course_plan") == 3
    assert not AuditLog.objects.filter(action="ai.costs_updated").exists()


def test_unknown_action_or_empty_body(admin, ai_on):
    resp = admin.put(f"{API}/ai/admin/costs", {"costs": {"poeme": 2}}, format="json")
    assert resp.status_code == 400 and resp.data["costs.poeme"] == ["Action inconnue."]
    resp = admin.put(f"{API}/ai/admin/costs", {}, format="json")
    assert resp.status_code == 400 and resp.data["code"] == "INVALID"


def test_update_costs_with_audit(admin, people, ai_on):
    resp = admin.put(f"{API}/ai/admin/costs", {"costs": {"course_plan": 5, "field_edit": "1"}}, format="json")
    assert resp.status_code == 200
    assert {c["action"]: c["credits"] for c in resp.data}["course_plan"] == 5
    log = AuditLog.objects.get(action="ai.costs_updated")
    assert log.details["changes"] == {"Plan d'un cours": {"old": 3, "new": 5}}
    assert log.get_action_display() == "Coûts de l'assistant IA modifiés"
    assert client_for(people["professor"]).get(f"{API}/ai/account").data["costs"]["course_plan"] == 5
    # Même valeur : rien de noté.
    admin.put(f"{API}/ai/admin/costs", {"costs": {"course_plan": 5}}, format="json")
    assert AuditLog.objects.filter(action="ai.costs_updated").count() == 1


def test_database_refuses_a_free_action(db):
    from django.db import IntegrityError, transaction

    with pytest.raises(IntegrityError), transaction.atomic():
        AIActionCost.objects.create(action="article", credits=0)


# --------------------------------------------------------------------------- #
# Statistiques
# --------------------------------------------------------------------------- #
def test_stats(admin, people, ai_on):
    prof = people["professor"]
    other = people["admin"]
    plan = make_plan(price=5000, credits=60)
    in_period = timezone.now() - timedelta(days=2)
    batch = give_credits(prof, 60, plan=plan, activated_at=in_period)
    give_credits(other, 60, plan=plan, activated_at=in_period)
    # Un achat ancien, hors période, dont les crédits ont expiré hier (10 perdus).
    old = give_credits(other, 10, plan=plan, activated_at=timezone.now() - timedelta(days=200),
                       expires_at=timezone.now() - timedelta(days=1))
    Payment.objects.filter(pk=old.payment_id).update(completed_at=timezone.now() - timedelta(days=200))

    for action in ("course_lesson", "course_lesson", "article"):
        usage = ai_credits.debit(prof, action)
        ai_credits.succeed(usage, tokens={"input_tokens": 1000, "output_tokens": 1000}, model="claude-opus-5-5")
    ai_credits.refund(ai_credits.debit(prof, "course_plan"), "AI_REFUSED")

    today = timezone.localdate()
    resp = admin.get(f"{API}/ai/admin/stats?from={today - timedelta(days=7)}&to={today}")
    assert resp.status_code == 200, resp.data
    data = resp.data
    assert data["revenue"] == 10000 and data["plans_sold"] == 2 and data["credits_sold"] == 120
    assert data["credits_used"] == 7
    assert data["credits_expired"] == 10
    assert data["requests"]["course_lesson"] == 2 and data["requests"]["article"] == 1
    assert data["requests"]["course_plan"] == 0 and data["failed_requests"] == 1
    # 3 × (1000 × 4 $ + 1000 × 20 $) par million de jetons
    assert data["estimated_cost_usd"] == pytest.approx(0.072)
    first = data["users"][0]
    assert first["user_id"] == prof.id and first["credits_used"] == 7 and first["credits_bought"] == 60
    assert first["balance"] == batch.credits_granted - 7 and first["email"] == prof.email
    assert {u["user_id"] for u in data["users"]} == {prof.id, other.id}

    # Hors période : rien.
    old_day = today - timedelta(days=100)
    empty = admin.get(f"{API}/ai/admin/stats?from={old_day}&to={old_day}").data
    assert empty["revenue"] == 0 and empty["users"] == []


def test_stats_dates(admin, ai_on):
    assert admin.get(f"{API}/ai/admin/stats").status_code == 200
    resp = admin.get(f"{API}/ai/admin/stats?from=2026-13-01")
    assert resp.status_code == 400 and resp.data["code"] == "INVALID_DATES"
    resp = admin.get(f"{API}/ai/admin/stats?from=2026-12-10&to=2026-12-01")
    assert resp.status_code == 400
