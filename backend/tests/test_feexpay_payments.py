"""
FeexPay payments: a payment is marked as paid only after the server has checked
the transaction with FeexPay's status API (amount and reference included).
The browser, the first FeexPay answer and the webhook payload are never trusted.
FeexPay itself is mocked (no network).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import time

import pytest
from django.core.management import call_command
from django.test import override_settings
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.content.models import Content
from apps.courses.models import Course, CourseStatus
from apps.enrollments.models import Enrollment
from apps.payments import feexpay
from apps.payments.models import Payment, PaymentStatus
from apps.permissions.models import Role

API = "/api/v1"

FEEXPAY = override_settings(
    PAYMENT_PROVIDER="feexpay",
    PAYMENT_SIMULATION_ALLOWED=False,
    FEEXPAY_API_KEY="test_key_unit",
    FEEXPAY_SHOP_ID="shop-unit",
    FEEXPAY_SANDBOX=True,
    FEEXPAY_WEBHOOK_SECRET="",
    FEEXPAY_WEBHOOK_TOKEN="",
)


@pytest.fixture
def roles(db):
    call_command("seed_permissions", verbosity=0)
    return {r.name: r for r in Role.objects.all()}


def _user(email, role, **extra):
    extra.setdefault("email_verified", True)
    user = User(email=email, name="Awa Koné", role=role, **extra)
    user.set_password("Password123!")
    user.save()
    return user


def _client(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


@pytest.fixture
def student(roles):
    return _user("awa@acathecpa.test", roles["student"])


@pytest.fixture
def course(roles):
    prof = _user("prof@acathecpa.test", roles["professor"])
    return Course.objects.create(
        title="Homilétique", instructor=prof, status=CourseStatus.PUBLISHED, is_free=False, price=5000.0
    )


class FakeFeexPay:
    """Records calls and answers like FeexPay's sandbox."""

    def __init__(self, monkeypatch):
        self.started = []
        self.status_answer = {"status": "PENDING"}
        self.start_answer = {"status": "PENDING"}
        self.start_error = None
        self.counter = 0
        monkeypatch.setattr(feexpay, "request_mobile_money", self._start)
        monkeypatch.setattr(feexpay, "request_card", self._start_card)
        monkeypatch.setattr(feexpay, "get_status", self._status)

    def _start(self, **kwargs):
        if self.start_error:
            raise self.start_error
        self.started.append(kwargs)
        self.counter += 1
        return {"reference": f"ref-{self.counter}", **self.start_answer}

    def _start_card(self, **kwargs):
        self.started.append(kwargs)
        return {"reference": "card-ref", "status": "PENDING", "payment_url": "https://pay.feexpay.test/x"}

    def _status(self, reference):
        return {"reference": reference, **self.status_answer}

    def succeed(self, payment, **override):
        self.status_answer = {
            "status": "SUCCESSFUL",
            "amount": int(payment.amount),
            "callback_info": payment.transaction_ref,
            **override,
        }


@pytest.fixture
def fake(monkeypatch):
    return FakeFeexPay(monkeypatch)


def _pay(client, **body):
    body.setdefault("payment_method", "mobile_money")
    body.setdefault("channel", "mtn")
    body.setdefault("phone_number", "+229 97 00 00 00")
    return client.post(f"{API}/payments/", body, format="json")


# --------------------------------------------------------------------------- #
@FEEXPAY
def test_checkout_config_lists_networks_and_sandbox(db):
    resp = APIClient().get(f"{API}/payments/config")
    assert resp.status_code == 200
    assert resp.data["provider"] == "feexpay" and resp.data["mode"] == "sandbox"
    assert resp.data["available"] is True
    assert "mtn" in {c["id"] for c in resp.data["mobile_money"]}


@FEEXPAY
def test_mobile_money_payment_is_paid_only_after_the_status_check(student, course, fake):
    client = _client(student)
    resp = _pay(client, course_id=course.id, amount=1)
    assert resp.status_code == 201, resp.data
    assert resp.data["status"] == "pending" and resp.data["amount"] == 5000.0
    sent = fake.started[0]
    assert sent["phone_number"] == "22997000000" and sent["amount"] == 5000
    payment = Payment.objects.get(pk=resp.data["id"])
    assert payment.provider_reference == "ref-1" and sent["callback_info"] == payment.transaction_ref

    # Still pending at FeexPay: still pending here, no enrolment.
    assert client.get(f"{API}/payments/{payment.id}").data["status"] == "pending"
    assert not Enrollment.objects.exists()

    fake.succeed(payment)
    Payment.objects.filter(pk=payment.pk).update(last_checked_at=None)
    resp = client.get(f"{API}/payments/{payment.id}")
    assert resp.data["status"] == "completed"
    # Paid course: the student is enrolled right away.
    assert Enrollment.objects.filter(user=student, course=course).exists()


@FEEXPAY
def test_an_immediate_success_answer_is_not_trusted(student, course, fake):
    fake.start_answer = {"status": "SUCCESSFUL"}
    fake.status_answer = {"status": "PENDING"}  # the status API disagrees
    resp = _pay(_client(student), course_id=course.id)
    assert resp.data["status"] == "pending"


@FEEXPAY
def test_wrong_amount_or_reference_is_refused(student, course, fake):
    client = _client(student)
    pid = _pay(client, course_id=course.id).data["id"]
    payment = Payment.objects.get(pk=pid)
    fake.succeed(payment, amount=100)
    resp = client.get(f"{API}/payments/{pid}")
    assert resp.data["status"] == "failed" and "montant" in resp.data["failure_message"]
    assert client.post(f"{API}/courses/{course.id}/enroll").status_code == 402

    pid = _pay(client, course_id=course.id).data["id"]
    payment = Payment.objects.get(pk=pid)
    fake.succeed(payment, callback_info="TXN-AUTRE")
    assert client.get(f"{API}/payments/{pid}").data["status"] == "failed"


@FEEXPAY
def test_provider_refusal_gives_a_french_message(student, course, fake):
    fake.start_error = feexpay.FeexPayError("bad", code="INVALID_PHONE_NUMBER", status=400)
    resp = _pay(_client(student), course_id=course.id)
    assert resp.status_code == 400 and resp.data["detail"] == "Numéro de téléphone invalide pour ce réseau."
    assert Payment.objects.get().status == PaymentStatus.FAILED


@FEEXPAY
def test_failed_payment_explains_why(student, course, fake):
    client = _client(student)
    pid = _pay(client, course_id=course.id).data["id"]
    fake.status_answer = {"status": "FAILED", "reason": "LOW_BALANCE_OR_PAYEE_LIMIT_REACHED_OR_NOT_ALLOWED"}
    resp = client.get(f"{API}/payments/{pid}")
    assert resp.data["status"] == "failed" and "Solde insuffisant" in resp.data["failure_message"]


@FEEXPAY
def test_card_payment_returns_the_feexpay_page(student, course, fake):
    resp = _pay(_client(student), course_id=course.id, payment_method="card", channel="", phone_number="+22997000000")
    assert resp.status_code == 201
    assert resp.data["payment_url"] == "https://pay.feexpay.test/x" and resp.data["channel"] == "card"
    assert "/paiement/retour?payment=" in fake.started[0]["return_url"]


@FEEXPAY
def test_premium_content_purchase(student, roles, fake):
    author = _user("auteur@acathecpa.test", roles["professor"])
    content = Content.objects.create(
        title="Doctrine", type="article", is_premium=True, price=1000, author=author, status="published"
    )
    client = _client(student)
    pid = _pay(client, content_id=content.id).data["id"]
    fake.succeed(Payment.objects.get(pk=pid))
    assert client.get(f"{API}/payments/{pid}").data["status"] == "completed"


@FEEXPAY
def test_buyer_must_have_confirmed_email(roles, course, fake):
    user = _user("nouveau@acathecpa.test", roles["student"], email_verified=False)
    resp = _pay(_client(user), course_id=course.id)
    assert resp.status_code == 403 and not fake.started


@FEEXPAY
def test_invalid_network_or_phone(student, course, fake):
    client = _client(student)
    assert _pay(client, course_id=course.id, channel="inconnu").status_code == 400
    assert _pay(client, course_id=course.id, phone_number="123").status_code == 400
    assert not fake.started


@FEEXPAY
def test_browser_cannot_confirm_its_own_payment(student, course, fake):
    client = _client(student)
    pid = _pay(client, course_id=course.id).data["id"]
    assert client.post(f"{API}/payments/{pid}/confirm").status_code == 403
    assert Payment.objects.get(pk=pid).status == PaymentStatus.PENDING


@override_settings(PAYMENT_PROVIDER="simulation", PAYMENT_SIMULATION_ALLOWED=False)
def test_simulation_is_refused_outside_development(student, course):
    client = _client(student)
    assert client.post(f"{API}/payments/", {"course_id": course.id}, format="json").status_code == 503
    payment = Payment.objects.create(user=student, course=course, amount=5000, transaction_ref="TXN-X")
    assert client.post(f"{API}/payments/{payment.id}/confirm").status_code == 403


@FEEXPAY
def test_not_configured_feexpay_is_reported(student, course):
    with override_settings(FEEXPAY_API_KEY=""):
        resp = _pay(_client(student), course_id=course.id)
    assert resp.status_code == 503


# --------------------------------------------------------------------------- #
# Webhook
# --------------------------------------------------------------------------- #
def _signed_headers(secret, body, timestamp=None, delivery="dlv-1"):
    timestamp = str(timestamp or int(time.time()))
    digest = hmac.new(secret.encode(), f"{timestamp}.{delivery}.".encode() + body, hashlib.sha256).hexdigest()
    return {
        "HTTP_X_FEEXPAY_TIMESTAMP": timestamp,
        "HTTP_X_FEEXPAY_DELIVERY_ID": delivery,
        "HTTP_X_FEEXPAY_SIGNATURE": f"v1={digest}",
    }


@FEEXPAY
def test_webhook_triggers_a_check_and_its_payload_is_not_trusted(student, course, fake):
    client = _client(student)
    url = f"{API}/payments/webhook/feexpay"
    pid = _pay(client, course_id=course.id).data["id"]
    body = json.dumps({"reference": "ref-1", "status": "SUCCESSFUL", "amount": 5000}).encode()

    # FeexPay's API says FAILED: the webhook's "SUCCESSFUL" is ignored.
    fake.status_answer = {"status": "FAILED", "reason": "PAYER_NOT_FOUND"}
    assert APIClient().post(url, body, content_type="application/json").status_code == 200
    assert Payment.objects.get(pk=pid).status == PaymentStatus.FAILED

    # Found through callback_info as well; completed once the API confirms it.
    pid = _pay(client, course_id=course.id).data["id"]
    payment = Payment.objects.get(pk=pid)
    fake.succeed(payment)
    body = json.dumps({"reference": payment.provider_reference, "callback_info": payment.transaction_ref}).encode()
    APIClient().post(url, body, content_type="application/json")
    assert Payment.objects.get(pk=pid).status == PaymentStatus.COMPLETED


@FEEXPAY
def test_webhook_signature_is_checked_when_a_secret_is_set(student, course, fake):
    pid = _pay(_client(student), course_id=course.id).data["id"]
    fake.succeed(Payment.objects.get(pk=pid))
    body = json.dumps({"reference": "ref-1"}).encode()
    with override_settings(FEEXPAY_WEBHOOK_SECRET="fxp_whsec_test"):
        url = f"{API}/payments/webhook/feexpay"
        bad = _signed_headers("autre-secret", body)
        assert APIClient().post(url, body, content_type="application/json", **bad).status_code == 401
        old = _signed_headers("fxp_whsec_test", body, timestamp=int(time.time()) - 3600)
        assert APIClient().post(url, body, content_type="application/json", **old).status_code == 401
        assert Payment.objects.get(pk=pid).status == PaymentStatus.PENDING
        good = _signed_headers("fxp_whsec_test", body)
        assert APIClient().post(url, body, content_type="application/json", **good).status_code == 200
    assert Payment.objects.get(pk=pid).status == PaymentStatus.COMPLETED


def test_phone_numbers_are_normalised():
    assert feexpay.normalize_phone("+229 97 00 00 00", "mtn") == "22997000000"
    assert feexpay.normalize_phone("97000000", "mtn") == "22997000000"
    assert feexpay.normalize_phone("00229 01 97 00 00 00", "moov") == "2290197000000"
    assert feexpay.clean_description("Cours n°12 : Théologie !") == "Cours n12 Theologie"


def test_certificate_needs_a_confirmed_email(roles, course):
    user = _user("nouveau@acathecpa.test", roles["student"], email_verified=False)
    Enrollment.objects.create(user=user, course=course)
    resp = _client(user).post(f"{API}/courses/{course.id}/me/check-certificate")
    assert resp.status_code == 403 and resp.data["code"] == "EmailNotVerified"


def test_certificate_codes_ignore_case(roles, course):
    from apps.enrollments.models import Certificate
    from django.utils import timezone

    user = _user("eleve@acathecpa.test", roles["student"])
    Certificate.objects.create(user=user, course=course, issue_date=timezone.now(),
                               verification_code="CERT-ABC123", certificate_url="/certificates/verify/CERT-ABC123")
    assert APIClient().get(f"{API}/certificates/verify/cert-abc123").status_code == 200
