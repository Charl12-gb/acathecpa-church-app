"""
Achat des abonnements IA par le paiement existant (POST /payments/ avec ai_plan_id).

- les crédits s'activent quand le paiement réussit, une seule fois ;
- un abonnement peut être acheté plusieurs fois (un achat payé n'est jamais
  « réutilisé ») ; seul un paiement encore en attente l'est ;
- crédits et durée figés au moment de l'achat ; expiration = jour du paiement
  réussi + durée, à 23:59:59 heure de l'académie.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone as dt_timezone

import pytest
from django.test import override_settings
from rest_framework.test import APIClient

from apps.ai_assist import credits as ai_credits
from apps.ai_assist.models import AICreditBatch
from apps.payments import services as payment_services
from apps.payments.models import Payment, PaymentStatus
from tests.ia_support import API, ai_on, client_for, make_plan, people, roles  # noqa: F401 (fixtures)
from tests.test_feexpay_payments import FEEXPAY, FakeFeexPay


def _buy(client, plan_id, **body):
    body.setdefault("payment_method", "mobile_money")
    return client.post(f"{API}/payments/", {"ai_plan_id": plan_id, **body}, format="json")


@pytest.fixture
def plan(db):
    return make_plan(name="Essentiel", price=5000, credits=60, validity_days=90)


@pytest.fixture
def paid_course(people):
    from apps.courses.models import Course, CourseStatus

    return Course.objects.create(title="Homilétique", instructor=people["professor"],
                                 status=CourseStatus.PUBLISHED, is_free=False, price=5000.0)


def test_simulated_purchase_activates_the_credits_once(people, ai_on, plan):
    prof = client_for(people["professor"])
    resp = _buy(prof, plan.id)
    assert resp.status_code == 201, resp.data
    assert resp.data["ai_plan_id"] == plan.id and resp.data["ai_plan_name"] == "Essentiel"
    assert resp.data["amount"] == 5000.0 and resp.data["status"] == "pending"
    payment_id = resp.data["id"]
    # Pas encore payé : aucun crédit utilisable.
    assert prof.get(f"{API}/ai/account").data["balance"] == 0

    assert prof.post(f"{API}/payments/{payment_id}/confirm", {}, format="json").data["status"] == "completed"
    account = prof.get(f"{API}/ai/account").data
    assert account["balance"] == 60
    assert account["batches"][0]["plan_name"] == "Essentiel"
    assert account["batches"][0]["credits_granted"] == 60 and account["batches"][0]["expired"] is False

    # Une deuxième confirmation, une activation répétée : rien de plus.
    prof.post(f"{API}/payments/{payment_id}/confirm", {}, format="json")
    ai_credits.activate_purchase(Payment.objects.get(pk=payment_id))
    assert ai_credits.balance(people["professor"].id) == 60
    assert AICreditBatch.objects.filter(payment_id=payment_id).count() == 1

    detail = prof.get(f"{API}/payments/{payment_id}").data
    assert detail["ai_plan_id"] == plan.id and detail["ai_plan_name"] == "Essentiel"
    history = prof.get(f"{API}/payments/me").data
    assert history[0]["ai_plan_name"] == "Essentiel" and history[0]["course_id"] is None


def test_the_same_plan_can_be_bought_again(people, ai_on, plan):
    prof = client_for(people["professor"])
    first = _buy(prof, plan.id).data["id"]
    prof.post(f"{API}/payments/{first}/confirm", {}, format="json")

    resp = _buy(prof, plan.id)
    assert resp.status_code == 201 and resp.data["id"] != first and not resp.data.get("reused")
    prof.post(f"{API}/payments/{resp.data['id']}/confirm", {}, format="json")
    assert ai_credits.balance(people["professor"].id) == 120


def test_a_pending_purchase_is_reused(people, ai_on, plan):
    prof = client_for(people["professor"])
    first = _buy(prof, plan.id)
    again = _buy(prof, plan.id)
    assert again.status_code == 200 and again.data["reused"] is True and again.data["id"] == first.data["id"]
    other = make_plan(name="Pro", price=12000, credits=160, validity_days=180)
    assert _buy(prof, other.id).status_code == 201


def test_inactive_or_unknown_plan_is_404(people, ai_on, plan):
    plan.is_active = False
    plan.save()
    prof = client_for(people["professor"])
    resp = _buy(prof, plan.id)
    assert resp.status_code == 404
    assert resp.data == {"detail": "Cet abonnement IA n'existe pas ou n'est plus proposé.", "code": "PLAN_NOT_FOUND"}
    assert _buy(prof, 999999).status_code == 404
    assert not Payment.objects.filter(ai_plan__isnull=False).exists()


def test_a_student_cannot_buy_a_plan(people, ai_on, plan):
    resp = _buy(client_for(people["student"]), plan.id)
    assert resp.status_code == 403 and resp.data["code"] == "FORBIDDEN"


def test_unconfirmed_email_cannot_buy(people, ai_on, plan):
    prof = people["professor"]
    prof.email_verified = False
    prof.save()
    assert _buy(client_for(prof), plan.id).status_code == 403


def test_two_targets_are_refused(people, ai_on, plan, paid_course):
    resp = client_for(people["professor"]).post(
        f"{API}/payments/", {"ai_plan_id": plan.id, "course_id": paid_course.id}, format="json",
    )
    assert resp.status_code == 400


def test_credits_and_duration_are_those_of_the_purchase(people, ai_on, plan):
    prof = client_for(people["professor"])
    payment_id = _buy(prof, plan.id).data["id"]
    # L'administration change l'abonnement pendant que la personne paie.
    plan.credits, plan.validity_days, plan.price = 10, 5, 9000
    plan.save()
    payment = Payment.objects.get(pk=payment_id)
    payment_services._mark_completed(payment)
    batch = AICreditBatch.objects.get(payment_id=payment_id)
    assert batch.credits_granted == 60 and batch.validity_days == 90 and batch.price == 5000
    assert batch.credits_remaining == 60


def test_expiry_is_the_end_of_the_last_day_in_academy_time(people, ai_on, plan):
    prof = client_for(people["professor"])
    payment = Payment.objects.get(pk=_buy(prof, plan.id).data["id"])
    payment.status = PaymentStatus.COMPLETED
    # Payé le 12/12/2026 à 23:30 à Porto-Novo (22:30 UTC).
    payment.completed_at = datetime(2026, 12, 12, 22, 30, tzinfo=dt_timezone.utc)
    payment.save()
    batch = ai_credits.activate_purchase(payment)
    # 90 jours : jusqu'au 12/03/2027 23:59:59 à Porto-Novo.
    assert batch.expires_at == datetime(2027, 3, 12, 22, 59, 59, tzinfo=dt_timezone.utc)
    assert batch.activated_at == payment.completed_at


# --------------------------------------------------------------------------- #
# FeexPay (simulé) : webhook en double, description
# --------------------------------------------------------------------------- #
@pytest.fixture
def fake(monkeypatch):
    return FakeFeexPay(monkeypatch)


def _feexpay_buy(client, plan_id, phone="+229 97 00 00 00"):
    return client.post(f"{API}/payments/", {
        "ai_plan_id": plan_id, "payment_method": "mobile_money", "channel": "mtn", "phone_number": phone,
    }, format="json")


@FEEXPAY
def test_feexpay_purchase_activates_once_even_with_two_webhooks(people, ai_on, plan, fake):
    prof = client_for(people["professor"])
    resp = _feexpay_buy(prof, plan.id)
    assert resp.status_code == 201, resp.data
    assert fake.started[0]["description"] == "ACATHECPA abonnement IA %d" % plan.id
    assert fake.started[0]["amount"] == 5000
    payment = Payment.objects.get(pk=resp.data["id"])
    fake.succeed(payment)
    body = json.dumps({"reference": payment.provider_reference, "callback_info": payment.transaction_ref}).encode()
    url = f"{API}/payments/webhook/feexpay"
    for _ in range(2):
        assert APIClient().post(url, body, content_type="application/json").status_code == 200
    # La page de retour vérifie aussi le paiement.
    assert prof.get(f"{API}/payments/{payment.id}").data["status"] == "completed"
    assert ai_credits.balance(people["professor"].id) == 60
    assert AICreditBatch.objects.get(payment=payment).credits_remaining == 60


@FEEXPAY
def test_feexpay_pending_purchase_reused_or_blocking(people, ai_on, plan, fake):
    prof = client_for(people["professor"])
    first = _feexpay_buy(prof, plan.id)
    same = _feexpay_buy(prof, plan.id)
    assert same.status_code == 200 and same.data["reused"] is True and same.data["id"] == first.data["id"]
    other_phone = _feexpay_buy(prof, plan.id, phone="+229 96 00 00 00")
    assert other_phone.status_code == 409 and other_phone.data["code"] == "PAYMENT_PENDING"
    assert len(fake.started) == 1

    # Payé : le même abonnement peut être racheté (nouveau paiement).
    paid = Payment.objects.get(pk=first.data["id"])
    fake.succeed(paid)
    assert payment_services.sync_payment(paid, force=True).status == PaymentStatus.COMPLETED
    fake.status_answer = {"status": "PENDING"}
    again = _feexpay_buy(prof, plan.id)
    assert again.status_code == 201 and again.data["id"] != first.data["id"]
    assert len(fake.started) == 2


@FEEXPAY
def test_feexpay_failed_payment_gives_no_credit(people, ai_on, plan, fake):
    prof = client_for(people["professor"])
    payment_id = _feexpay_buy(prof, plan.id).data["id"]
    fake.status_answer = {"status": "FAILED", "reason": "PAYER_NOT_FOUND"}
    assert prof.get(f"{API}/payments/{payment_id}").data["status"] == "failed"
    assert ai_credits.balance(people["professor"].id) == 0


def test_payment_constraint_accepts_exactly_one_target(people, plan):
    from django.db import IntegrityError, transaction

    with pytest.raises(IntegrityError), transaction.atomic():
        Payment.objects.create(user=people["professor"], amount=10, status=PaymentStatus.PENDING)
    Payment.objects.create(user=people["professor"], ai_plan=plan, amount=10)


@override_settings(PAYMENT_PROVIDER="simulation", PAYMENT_SIMULATION_ALLOWED=True)
def test_course_purchases_still_reuse_a_paid_payment(people, paid_course, ai_on):
    student = client_for(people["student"])
    first = student.post(f"{API}/payments/", {"course_id": paid_course.id}, format="json")
    student.post(f"{API}/payments/{first.data['id']}/confirm", {}, format="json")
    again = student.post(f"{API}/payments/", {"course_id": paid_course.id}, format="json")
    assert again.status_code == 400  # « Vous avez déjà payé pour ce cours. »


def test_account_with_an_unpaid_purchase_can_be_deleted_with_its_data(people, ai_on, plan):
    from apps.accounts.hierarchy import delete_account_with_data

    prof = people["professor"]
    payment_id = _buy(client_for(prof), plan.id).data["id"]
    assert AICreditBatch.objects.filter(payment_id=payment_id).exists()
    delete_account_with_data(prof, actor=people["super_admin"])
    assert not Payment.objects.filter(pk=payment_id).exists()
    assert not AICreditBatch.objects.exists()
