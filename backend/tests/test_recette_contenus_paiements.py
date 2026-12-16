"""
Recette du 15/12 : articles et podcasts, paiements.

- un contenu créé renvoie son numéro ; description limitée à 300 caractères ;
  image de couverture ; date de publication (affichage et ordre des listes) ;
- un contenu acheté ne peut pas être supprimé, et un paiement n'est jamais
  effacé avec son contenu ;
- un achat, un seul débit : une nouvelle tentative réutilise le paiement en
  attente au lieu d'envoyer une seconde demande au téléphone ;
- messages français sans nom de champ ; « service indisponible » distinct
  d'une erreur de numéro ; numéros de test du bac à sable cohérents.

FeexPay est toujours simulé (aucun appel réseau).
"""
from __future__ import annotations

from datetime import timedelta

import pytest
from django.core.management import call_command
from django.db.models import ProtectedError
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.content.models import Content, ContentFormat, ContentStatus
from apps.courses.models import Course, CourseStatus
from apps.enrollments.models import Enrollment
from apps.payments import feexpay, services
from apps.payments.models import Payment, PaymentStatus
from apps.permissions.models import Role

API = "/api/v1"

FEEXPAY = override_settings(
    PAYMENT_PROVIDER="feexpay",
    PAYMENT_SIMULATION_ALLOWED=False,
    FEEXPAY_API_KEY="test_key_unit",
    FEEXPAY_SHOP_ID="shop-unit",
    FEEXPAY_SANDBOX=True,
    FEEXPAY_CARD_ENABLED=True,
    FEEXPAY_WEBHOOK_SECRET="",
    FEEXPAY_WEBHOOK_TOKEN="",
)
SIMULATION = override_settings(PAYMENT_PROVIDER="simulation", PAYMENT_SIMULATION_ALLOWED=True)


@pytest.fixture
def roles(db):
    call_command("seed_permissions", verbosity=0)
    return {r.name: r for r in Role.objects.all()}


def _user(email, role, name="Afiavi Houngbédji"):
    user = User(email=email, name=name, role=role, email_verified=True)
    user.set_password("Password123!")
    user.save()
    return user


def _client(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


@pytest.fixture
def prof(roles):
    return _user("koffi.agbo@acathecpa.test", roles["professor"], "Koffi Agbo")


@pytest.fixture
def admin(roles):
    return _user("admin.recette@acathecpa.test", roles["admin"], "Edem Lawson")


@pytest.fixture
def student(roles):
    return _user("afiavi@acathecpa.test", roles["student"])


@pytest.fixture
def course(prof):
    return Course.objects.create(
        title="Homilétique", instructor=prof, status=CourseStatus.PUBLISHED, is_free=False, price=5000.0
    )


@pytest.fixture
def premium(prof):
    return Content.objects.create(
        title="Prier avec les Psaumes", type="podcast", format="audio", status="published",
        is_premium=True, price=1500, media_url="/media/uploads/audio/psaumes.mp3", author=prof,
    )


# =========================================================================== #
# Contenus
# =========================================================================== #
def _post(client, **body):
    payload = {"title": "La grâce au quotidien", "type": "article", "format": "text", "status": "draft"}
    payload.update(body)
    return client.post(f"{API}/contents/", payload, format="json")


def test_creating_a_content_returns_its_number(prof):
    resp = _post(_client(prof))
    assert resp.status_code == 201, resp.data
    assert resp.data["id"] == Content.objects.get().id
    assert resp.data["author"]["id"] == prof.id and resp.data["updated_at"]


def test_description_is_limited_to_300_characters(prof):
    client = _client(prof)
    resp = _post(client, description="x" * 301)
    assert resp.status_code == 400
    assert resp.data["description"][0] == "La description ne doit pas dépasser 300 caractères."
    assert not Content.objects.exists()
    assert _post(client, description="x" * 300).status_code == 201


def test_cover_image_is_saved_and_shown_publicly(prof):
    resp = _post(_client(prof), status="published", cover_url="/media/uploads/image/couverture.jpg")
    assert resp.data["cover_url"] == "/media/uploads/image/couverture.jpg"
    rows = APIClient().get(f"{API}/contents/").data
    rows = rows["results"] if isinstance(rows, dict) else rows
    assert rows[0]["cover_url"] == "/media/uploads/image/couverture.jpg"


def test_a_pdf_content_needs_a_pdf_file(prof):
    client = _client(prof)
    resp = _post(client, format="pdf", media_url="http://localhost:8000/media/uploads/document/notes.docx")
    assert resp.status_code == 400
    assert resp.data["media_url"][0] == "Pour un contenu au format PDF, envoyez un fichier PDF."
    resp = _post(client, format="pdf", media_url="http://localhost:8000/media/uploads/document/Notes.PDF")
    assert resp.status_code == 201


def test_publication_date_is_set_when_published_and_kept(prof):
    client = _client(prof)
    content_id = _post(client).data["id"]
    content = Content.objects.get(pk=content_id)
    assert content.published_at is None  # a draft has no publication date

    resp = client.post(f"{API}/contents/{content_id}/publish")
    assert resp.status_code == 200 and resp.data["published_at"]
    content.refresh_from_db()
    first = content.published_at
    assert first is not None

    # Back to draft and republished: the first publication date stays.
    client.patch(f"{API}/contents/{content_id}", {"status": "draft"}, format="json")
    client.patch(f"{API}/contents/{content_id}", {"status": "published"}, format="json")
    content.refresh_from_db()
    assert content.published_at == first


def test_public_list_follows_the_publication_date(prof):
    old_draft = Content.objects.create(title="Écrit en mars", type="article", author=prof)
    recent = Content.objects.create(title="Écrit hier", type="article", author=prof, status="published")
    Content.objects.filter(pk=recent.pk).update(published_at=timezone.now() - timedelta(days=5))
    # Written first, published last: first in the list (« À la une »).
    old_draft.status = ContentStatus.PUBLISHED
    old_draft.save()
    rows = APIClient().get(f"{API}/contents/", {"type": "article"}).data
    rows = rows["results"] if isinstance(rows, dict) else rows
    assert [r["title"] for r in rows] == ["Écrit en mars", "Écrit hier"]
    assert rows[0]["published_at"]


def test_status_change_answers_the_update_date(admin, prof):
    content = Content.objects.create(title="Le jeûne", type="article", author=prof)
    resp = _client(admin).patch(f"{API}/contents/{content.id}", {"status": "published"}, format="json")
    assert resp.status_code == 200
    assert resp.data["status"] == "published" and resp.data["updated_at"] and resp.data["published_at"]


def test_french_labels():
    assert ContentStatus.PUBLISHED.label == "Publié" and ContentStatus.DRAFT.label == "Brouillon"
    assert ContentFormat.TEXT.label == "Texte" and ContentFormat.VIDEO.label == "Vidéo"
    assert PaymentStatus.PENDING.label == "En attente"


# --------------------------------------------------------------------------- #
# Suppression d'un contenu acheté
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("who", ["author", "admin"])
def test_a_bought_content_cannot_be_deleted(who, admin, prof, student, premium):
    paid = Payment.objects.create(user=student, content=premium, amount=1500, status=PaymentStatus.COMPLETED,
                                  transaction_ref="TXN-PAYE")
    resp = _client(prof if who == "author" else admin).delete(f"{API}/contents/{premium.id}")
    assert resp.status_code == 400
    assert resp.data["detail"] == (
        "Ce contenu a déjà été acheté : il ne peut pas être supprimé. Vous pouvez le dépublier."
    )
    assert Content.objects.filter(pk=premium.id).exists() and Payment.objects.filter(pk=paid.pk).exists()


def test_a_payment_is_never_erased_with_its_content(student, premium):
    Payment.objects.create(user=student, content=premium, amount=1500, status=PaymentStatus.COMPLETED,
                           transaction_ref="TXN-PAYE")
    with pytest.raises(ProtectedError):
        premium.delete()


def test_a_content_with_a_purchase_in_progress_cannot_be_deleted(prof, student, premium):
    Payment.objects.create(user=student, content=premium, amount=1500, transaction_ref="TXN-ATTENTE")
    resp = _client(prof).delete(f"{API}/contents/{premium.id}")
    assert resp.status_code == 400 and "en cours de validation" in resp.data["detail"]
    assert Content.objects.filter(pk=premium.id).exists()


def test_failed_or_abandoned_attempts_do_not_block_the_deletion(prof, student, premium):
    Payment.objects.create(user=student, content=premium, amount=1500, status=PaymentStatus.FAILED,
                           failure_reason="PAYER_NOT_FOUND", transaction_ref="TXN-ECHEC")
    old = Payment.objects.create(user=student, content=premium, amount=1500, transaction_ref="TXN-VIEUX")
    Payment.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(hours=2))
    assert _client(prof).delete(f"{API}/contents/{premium.id}").status_code == 204
    assert not Content.objects.filter(pk=premium.id).exists() and not Payment.objects.exists()


def test_a_free_content_is_still_deleted(prof):
    content = Content.objects.create(title="Brouillon", type="article", author=prof)
    assert _client(prof).delete(f"{API}/contents/{content.id}").status_code == 204


# =========================================================================== #
# Paiements : un achat, un seul débit
# =========================================================================== #
class FakeFeexPay:
    """Answers like FeexPay's sandbox; counts the requests sent to a phone."""

    def __init__(self, monkeypatch):
        self.started = []
        self.status_answer = {"status": "PENDING"}
        self.start_error = None
        monkeypatch.setattr(feexpay, "request_mobile_money", self._start)
        monkeypatch.setattr(feexpay, "request_card", self._start)
        monkeypatch.setattr(feexpay, "get_status", self._status)
        monkeypatch.setattr(feexpay, "find_by_callback_info", self._find)

    def _start(self, **kwargs):
        self.started.append(kwargs)
        if self.start_error:
            raise self.start_error
        return {"reference": f"ref-{len(self.started)}", "status": "PENDING"}

    def _status(self, reference):
        return {"reference": reference, **self.status_answer}

    def _find(self, callback_info):
        if self.status_answer.get("status") == "NOT_FOUND":
            raise feexpay.FeexPayError("introuvable", code="HTTP_404", status=404)
        return {"reference": "ref-retrouvee", "callback_info": callback_info, **self.status_answer}

    def succeed(self, payment):
        self.status_answer = {"status": "SUCCESSFUL", "amount": int(payment.amount),
                              "callback_info": payment.transaction_ref}


@pytest.fixture
def fake(monkeypatch):
    return FakeFeexPay(monkeypatch)


def _pay(client, **body):
    body.setdefault("payment_method", "mobile_money")
    body.setdefault("channel", "mtn")
    body.setdefault("phone_number", "+229 01 97 00 00 00")
    return client.post(f"{API}/payments/", body, format="json")


@FEEXPAY
def test_a_second_attempt_reuses_the_pending_payment(student, course, fake):
    client = _client(student)
    first = _pay(client, course_id=course.id)
    assert first.status_code == 201
    again = _pay(client, course_id=course.id)
    assert again.status_code == 200, again.data
    assert again.data["id"] == first.data["id"] and again.data["reused"] is True
    assert again.data["status"] == "pending"
    assert len(fake.started) == 1  # one request to the phone, never two
    assert Payment.objects.count() == 1


@FEEXPAY
def test_another_number_while_a_payment_waits_is_refused(student, course, fake):
    client = _client(student)
    first = _pay(client, course_id=course.id)
    resp = _pay(client, course_id=course.id, phone_number="+229 01 66 00 00 00")
    assert resp.status_code == 409
    assert resp.data["code"] == "PAYMENT_PENDING" and resp.data["payment_id"] == first.data["id"]
    assert resp.data["detail"] == (
        "Une demande de paiement pour cet achat attend déjà votre validation sur le +229 01 97 00 00 00. "
        "Validez-la sur ce téléphone, ou réessayez dans quelques minutes."
    )
    card = _pay(client, course_id=course.id, payment_method="card", channel="", phone_number="+22901970000")
    assert card.status_code == 409
    assert len(fake.started) == 1


@FEEXPAY
def test_a_payment_validated_meanwhile_is_not_charged_again(student, course, fake):
    client = _client(student)
    first = _pay(client, course_id=course.id)
    fake.succeed(Payment.objects.get(pk=first.data["id"]))
    resp = _pay(client, course_id=course.id)
    assert resp.status_code == 200 and resp.data["status"] == "completed" and resp.data["id"] == first.data["id"]
    assert Enrollment.objects.filter(user=student, course=course).exists()
    assert len(fake.started) == 1


@FEEXPAY
def test_an_old_pending_payment_is_closed_before_a_new_one(student, course, fake):
    client = _client(student)
    first = _pay(client, course_id=course.id)
    Payment.objects.filter(pk=first.data["id"]).update(created_at=timezone.now() - timedelta(minutes=30))
    resp = _pay(client, course_id=course.id, phone_number="+229 01 66 00 00 00")
    assert resp.status_code == 201 and resp.data["id"] != first.data["id"]
    old = Payment.objects.get(pk=first.data["id"])
    assert old.status == PaymentStatus.FAILED and old.failure_reason == "EXPIRED"
    assert Payment.objects.filter(status=PaymentStatus.PENDING).count() == 1


@FEEXPAY
def test_a_late_success_of_a_closed_payment_is_still_recorded(student, course, fake):
    client = _client(student)
    first = _pay(client, course_id=course.id)
    Payment.objects.filter(pk=first.data["id"]).update(created_at=timezone.now() - timedelta(minutes=30))
    _pay(client, course_id=course.id)  # closes the first one as expired
    old = Payment.objects.get(pk=first.data["id"])
    fake.succeed(old)
    services.handle_feexpay_webhook({"reference": old.provider_reference})
    old.refresh_from_db()
    assert old.status == PaymentStatus.COMPLETED  # money taken: recorded, access given


@FEEXPAY
def test_premium_content_follows_the_same_rule(student, premium, fake):
    client = _client(student)
    first = _pay(client, content_id=premium.id)
    again = _pay(client, content_id=premium.id)
    assert again.status_code == 200 and again.data["id"] == first.data["id"]
    assert len(fake.started) == 1


@SIMULATION
def test_simulated_checkout_reuses_its_pending_payment(student, course):
    client = _client(student)
    first = client.post(f"{API}/payments/", {"course_id": course.id}, format="json")
    again = client.post(f"{API}/payments/", {"course_id": course.id}, format="json")
    assert first.status_code == 201 and again.status_code == 200
    assert again.data["id"] == first.data["id"] and Payment.objects.count() == 1


# --------------------------------------------------------------------------- #
# Messages : service indisponible, numéro, moyen de paiement
# --------------------------------------------------------------------------- #
SERVICE_DOWN = "Le service de paiement ne répond pas pour le moment. Réessayez dans quelques minutes."


@FEEXPAY
@pytest.mark.parametrize("code", ["HTTP_502", "HTTP_503", "UNREACHABLE", "BAD_RESPONSE"])
def test_provider_down_does_not_blame_the_number(student, course, fake, code):
    fake.start_error = feexpay.FeexPayError("Bad Gateway", code=code, status=502)
    resp = _pay(_client(student), course_id=course.id)
    assert resp.status_code == 503
    assert resp.data["detail"] == SERVICE_DOWN and "numéro" not in resp.data["detail"]


@FEEXPAY
@pytest.mark.parametrize("body", [b"<html>Bad Gateway</html>", b'{"error": "Bad Gateway"}'])
def test_a_502_from_feexpay_is_reported_as_service_down(monkeypatch, body, db):
    import io
    import urllib.error

    def answer_502(request, timeout=None):
        raise urllib.error.HTTPError(request.full_url, 502, "Bad Gateway", {}, io.BytesIO(body))

    monkeypatch.setattr(feexpay.urllib.request, "urlopen", answer_502)
    with pytest.raises(feexpay.FeexPayError) as exc:
        feexpay.get_status("ref-1")
    assert exc.value.code == "HTTP_502"
    assert services.start_error_message(exc.value.code) == SERVICE_DOWN


@FEEXPAY
def test_after_a_timeout_the_request_received_by_feexpay_is_reused(student, course, fake):
    client = _client(student)
    fake.start_error = feexpay.FeexPayError("timed out", code="UNREACHABLE")
    first = _pay(client, course_id=course.id)
    assert first.status_code == 503
    # FeexPay had received it: the phone shows the request. No second one.
    fake.start_error = None
    fake.status_answer = {"status": "PENDING"}
    again = _pay(client, course_id=course.id)
    assert again.status_code == 200 and again.data["id"] == first.data["payment_id"]
    assert again.data["status"] == "pending" and len(fake.started) == 1


@FEEXPAY
def test_after_a_timeout_a_request_unknown_to_feexpay_lets_the_buyer_retry(student, course, fake):
    client = _client(student)
    fake.start_error = feexpay.FeexPayError("timed out", code="UNREACHABLE")
    _pay(client, course_id=course.id)
    fake.start_error = None
    fake.status_answer = {"status": "NOT_FOUND"}
    resp = _pay(client, course_id=course.id)
    assert resp.status_code == 201 and len(fake.started) == 2


@FEEXPAY
def test_number_errors_still_say_to_check_the_number(student, course, fake):
    fake.start_error = feexpay.FeexPayError("bad", code="INVALID_MSISDN_FORMAT", status=400)
    resp = _pay(_client(student), course_id=course.id)
    assert resp.status_code == 400 and "Vérifiez le numéro" in resp.data["detail"]

    fake.start_error = feexpay.FeexPayError("bad", code="SHOP_NOT_ACTIVE", status=400)
    resp = _pay(_client(student), course_id=course.id)
    assert resp.data["detail"] == "Le paiement n'a pas pu être lancé. Réessayez dans quelques minutes."


@FEEXPAY
def test_sandbox_test_numbers_are_the_same_everywhere(student, course, fake):
    notice = APIClient().get(f"{API}/payments/config").data["sandbox_notice"]
    fake.start_error = feexpay.FeexPayError("bad", code="INVALID_SANDBOX_TEST_NUMBER", status=400)
    message = _pay(_client(student), course_id=course.id).data["detail"]
    for ending in ("00", "01", "05"):
        assert ending in notice and ending in message
    assert feexpay.SANDBOX_TEST_NUMBERS in notice and feexpay.SANDBOX_TEST_NUMBERS in message


@FEEXPAY
def test_no_sandbox_notice_in_production(db):
    with override_settings(FEEXPAY_SANDBOX=False):
        assert APIClient().get(f"{API}/payments/config").data["sandbox_notice"] is None


@FEEXPAY
def test_refusals_have_no_technical_field_name(student, course, fake):
    client = _client(student)
    resp = _pay(client, course_id=course.id, payment_method="bank_transfer")
    assert resp.status_code == 400
    assert resp.data == {"detail": "Le virement bancaire n'est pas proposé en ligne.", "field": "payment_method"}

    resp = _pay(client, course_id=course.id, payment_method="paypal")
    assert resp.data["detail"] == "Choisissez un moyen de paiement proposé : Mobile Money ou carte bancaire."

    resp = _pay(client, course_id=course.id, phone_number="123")
    assert resp.data == {"detail": "Numéro Mobile Money invalide pour ce pays.", "field": "phone_number"}

    resp = _pay(client)
    assert resp.data == {"detail": "Choisissez le cours ou le contenu à acheter."}

    with override_settings(FEEXPAY_CARD_ENABLED=False):
        resp = _pay(client, course_id=course.id, payment_method="card")
    assert resp.data["detail"] == "Le paiement par carte n'est pas disponible."
    assert not fake.started


# =========================================================================== #
# Relecture de sécurité (16/12)
# =========================================================================== #
# --- C2 : liens de média et texte des contenus ------------------------------ #
UPLOADED = "http://localhost:8000/media/uploads"


@pytest.mark.parametrize("fmt, media_url, message", [
    ("pdf", "javascript:alert(document.domain)//x.pdf", "Pour un contenu au format PDF, envoyez un fichier PDF."),
    ("pdf", "data:application/pdf;base64,JVBERi0=", "Pour un contenu au format PDF, envoyez un fichier PDF."),
    ("pdf", "https://pirate.example/media/uploads/document/x.pdf",
     "Pour un contenu au format PDF, envoyez un fichier PDF."),
    ("audio", "https://cdn.example/episode.mp3",
     "Pour un contenu audio, envoyez un fichier audio (MP3, WAV, OGG, M4A, AAC, FLAC)."),
    ("audio", f"{UPLOADED}/document/notes.pdf",
     "Pour un contenu audio, envoyez un fichier audio (MP3, WAV, OGG, M4A, AAC, FLAC)."),
    ("video", "javascript:alert(1)", None),
    ("video", "https://pirate.example/page.html", None),
    ("video", f"{UPLOADED}/document/notes.pdf",
     "Pour un contenu vidéo, envoyez un fichier vidéo (MP4, WebM, MOV, M4V, OGG, AVI) "
     "ou indiquez le lien d'une vidéo YouTube ou Vimeo."),
    ("text", "vbscript:msgbox(1)", "Lien du fichier invalide : envoyez le fichier depuis l'éditeur."),
    (None, "javascript:alert(1)", "Lien du fichier invalide : envoyez le fichier depuis l'éditeur."),
])
def test_media_links_that_could_run_a_script_are_refused(prof, fmt, media_url, message):
    resp = _post(_client(prof), format=fmt, media_url=media_url, status="published")
    assert resp.status_code == 400, resp.data
    if message:
        assert resp.data["media_url"][0] == message
    assert not Content.objects.exists()


@pytest.mark.parametrize("fmt, media_url", [
    ("pdf", f"{UPLOADED}/document/cours.pdf"),
    ("pdf", "/media/uploads/document/cours.pdf"),
    ("audio", f"{UPLOADED}/audio/episode.m4a"),
    ("video", "https://www.youtube.com/watch?v=dQw4w9WgXcQ"),
    ("video", "https://vimeo.com/76979871"),
    ("video", f"{UPLOADED}/video/episode.mp4"),
    ("text", f"{UPLOADED}/image/illustration.png"),
])
def test_uploaded_files_and_youtube_or_vimeo_are_accepted(prof, fmt, media_url):
    resp = _post(_client(prof), format=fmt, media_url=media_url)
    assert resp.status_code == 201, resp.data
    assert resp.data["media_url"] == media_url


def test_the_media_link_is_checked_when_only_the_format_changes(prof):
    client = _client(prof)
    content_id = _post(client, format="text", media_url=f"{UPLOADED}/image/illustration.png").data["id"]
    resp = client.patch(f"{API}/contents/{content_id}", {"format": "pdf"}, format="json")
    assert resp.status_code == 400 and resp.data["media_url"][0] == "Pour un contenu au format PDF, envoyez un fichier PDF."


@pytest.mark.parametrize("cover", ["javascript:alert(1)", "data:image/svg+xml,<svg onload=alert(1)>",
                                   f"{UPLOADED}/document/notes.pdf", "https://pirate.example/x.png"])
def test_the_cover_must_be_an_uploaded_picture(prof, cover):
    resp = _post(_client(prof), cover_url=cover)
    assert resp.status_code == 400
    assert resp.data["cover_url"][0] == "Image de couverture invalide : envoyez une image depuis l'éditeur."


def test_the_text_is_stored_as_written_and_cleaned_when_shown(prof):
    # No HTML cleaner on the server: the site cleans every text before showing
    # it (front: services/ui/safeHtml.ts, tested in ContentPages.spec.ts).
    body = "<p>Bonjour</p><img src=x onerror=alert(1)>"
    resp = _post(_client(prof), content_body=body, status="published")
    assert resp.status_code == 201
    assert APIClient().get(f"{API}/contents/{resp.data['id']}").data["content_body"] == body


# --- I4 : cours non publié --------------------------------------------------- #
COURSE_NOT_OPEN = "Cette formation n'est pas ouverte aux inscriptions pour le moment."


@SIMULATION
def test_a_draft_course_cannot_be_bought(student, prof):
    draft = Course.objects.create(title="Payant", instructor=prof, status=CourseStatus.DRAFT, is_free=False, price=5000)
    resp = _client(student).post(f"{API}/payments/", {"course_id": draft.id}, format="json")
    assert resp.status_code == 400 and resp.data["detail"] == COURSE_NOT_OPEN
    assert not Payment.objects.exists()


@FEEXPAY
def test_a_draft_course_cannot_be_bought_with_feexpay(student, prof, fake):
    draft = Course.objects.create(title="Payant", instructor=prof, status=CourseStatus.DRAFT, is_free=False, price=5000)
    resp = _pay(_client(student), course_id=draft.id)
    assert resp.status_code == 400 and resp.data["detail"] == COURSE_NOT_OPEN
    assert not fake.started and not Payment.objects.exists()


@SIMULATION
def test_a_draft_content_is_not_on_sale(student, premium):
    Content.objects.filter(pk=premium.pk).update(status=ContentStatus.DRAFT)
    resp = _client(student).post(f"{API}/payments/", {"content_id": premium.id}, format="json")
    assert resp.status_code == 400 and resp.data["detail"] == "Ce contenu n'est pas en vente pour le moment."


@SIMULATION
def test_paid_course_unpublished_meanwhile_still_enrols_the_buyer(student, course):
    client = _client(student)
    pid = client.post(f"{API}/payments/", {"course_id": course.id}, format="json").data["id"]
    Course.objects.filter(pk=course.pk).update(status=CourseStatus.DRAFT)
    resp = client.post(f"{API}/payments/{pid}/confirm", {}, format="json")
    assert resp.status_code == 200 and resp.data["status"] == "completed"
    assert Enrollment.objects.filter(user=student, course=course).exists()


@FEEXPAY
def test_feexpay_success_after_unpublishing_still_enrols_the_buyer(student, course, fake):
    pid = _pay(_client(student), course_id=course.id).data["id"]
    Course.objects.filter(pk=course.pk).update(status=CourseStatus.DRAFT)
    payment = Payment.objects.get(pk=pid)
    fake.succeed(payment)
    services.handle_feexpay_webhook({"reference": payment.provider_reference})
    assert Payment.objects.get(pk=pid).status == PaymentStatus.COMPLETED
    assert Enrollment.objects.filter(user=student, course=course).exists()


@SIMULATION
def test_an_enrolment_failure_after_payment_is_logged(student, course, monkeypatch, caplog):
    from apps.enrollments import services as enrollments

    monkeypatch.setattr(enrollments, "enroll_student_in_course", lambda *args, **kwargs: "NotFound")
    client = _client(student)
    pid = client.post(f"{API}/payments/", {"course_id": course.id}, format="json").data["id"]
    with caplog.at_level("ERROR", logger="apps.payments.services"):
        assert client.post(f"{API}/payments/{pid}/confirm", {}, format="json").data["status"] == "completed"
    assert any("enrolment failed" in r.getMessage() and r.levelname == "ERROR" for r in caplog.records)


# --- I5 : suppression et paiements incertains -------------------------------- #
def _uncertain(student, content, reason="EXPIRED", minutes=11):
    payment = Payment.objects.create(user=student, content=content, amount=content.price, provider="feexpay",
                                     status=PaymentStatus.FAILED, failure_reason=reason, transaction_ref=f"TXN-{reason}")
    Payment.objects.filter(pk=payment.pk).update(created_at=timezone.now() - timedelta(minutes=minutes))
    return payment


UNCONFIRMED = (
    "Un achat de ce contenu attend encore la réponse du service de paiement : "
    "il ne peut pas être supprimé. Vous pouvez le dépublier."
)


@FEEXPAY
@pytest.mark.parametrize("reason, minutes", [("EXPIRED", 11), ("UNREACHABLE", 60 * 24 * 30), ("HTTP_502", 45)])
def test_an_uncertain_payment_blocks_the_deletion_whatever_its_age(prof, student, premium, fake, reason, minutes):
    payment = _uncertain(student, premium, reason, minutes)
    fake.status_answer = {"status": "PENDING"}
    resp = _client(prof).delete(f"{API}/contents/{premium.id}")
    assert resp.status_code == 400 and resp.data["detail"] == UNCONFIRMED
    assert Payment.objects.filter(pk=payment.pk).exists() and Content.objects.filter(pk=premium.pk).exists()


@FEEXPAY
def test_feexpay_unreachable_keeps_the_payment_and_the_content(prof, student, premium, monkeypatch, fake):
    payment = _uncertain(student, premium)

    def unreachable(*args, **kwargs):
        raise feexpay.FeexPayError("timed out", code="UNREACHABLE")

    monkeypatch.setattr(feexpay, "find_by_callback_info", unreachable)
    assert _client(prof).delete(f"{API}/contents/{premium.id}").status_code == 400
    assert Payment.objects.filter(pk=payment.pk).exists()


@FEEXPAY
def test_an_uncertain_payment_found_paid_makes_the_content_bought(prof, student, premium, fake):
    payment = _uncertain(student, premium)
    fake.succeed(payment)
    resp = _client(prof).delete(f"{API}/contents/{premium.id}")
    assert resp.status_code == 400 and resp.data["detail"].startswith("Ce contenu a déjà été acheté")
    assert Payment.objects.get(pk=payment.pk).status == PaymentStatus.COMPLETED


@FEEXPAY
def test_an_uncertain_payment_settled_as_failed_no_longer_blocks(prof, student, premium, fake):
    _uncertain(student, premium)
    fake.status_answer = {"status": "FAILED", "reason": "CANCELLED"}
    assert _client(prof).delete(f"{API}/contents/{premium.id}").status_code == 204
    assert not Payment.objects.exists()


@FEEXPAY
def test_a_purchase_started_during_the_deletion_keeps_the_content(prof, student, premium, fake, monkeypatch):
    from apps.content import services as content_services

    monkeypatch.setattr(content_services, "deletion_refusal", lambda content: None)  # started just after the check
    payment = Payment.objects.create(user=student, content=premium, amount=1500, provider="feexpay",
                                     transaction_ref="TXN-COURSE")
    resp = _client(prof).delete(f"{API}/contents/{premium.id}")
    assert resp.status_code == 400 and "en cours de validation" in resp.data["detail"]
    assert Payment.objects.filter(pk=payment.pk).exists() and Content.objects.filter(pk=premium.pk).exists()


# --- M3 : webhook, réponse incomplète, verrou ------------------------------- #
@FEEXPAY
def test_webhook_without_secret_is_refused_outside_the_sandbox(student, course, fake):
    pid = _pay(_client(student), course_id=course.id).data["id"]
    payment = Payment.objects.get(pk=pid)
    fake.succeed(payment)
    calls = []
    original = feexpay.get_status
    feexpay.get_status = lambda ref: calls.append(ref) or original(ref)
    try:
        body = {"reference": payment.provider_reference}
        with override_settings(FEEXPAY_SANDBOX=False):
            resp = APIClient().post(f"{API}/payments/webhook/feexpay", body, format="json")
            assert resp.status_code == 401 and not calls
            with override_settings(FEEXPAY_WEBHOOK_TOKEN="jeton-webhook"):
                resp = APIClient().post(f"{API}/payments/webhook/feexpay", body, format="json",
                                        HTTP_AUTHORIZATION="Bearer jeton-webhook")
                assert resp.status_code == 200
    finally:
        feexpay.get_status = original
    assert Payment.objects.get(pk=pid).status == PaymentStatus.COMPLETED


@FEEXPAY
@pytest.mark.parametrize("missing", ["amount", "callback_info"])
def test_a_success_missing_a_detail_is_validated_and_logged(student, course, fake, missing, caplog):
    # The platform asked FeexPay itself with the reference FeexPay gave: a
    # missing field must not leave a real payment pending forever.
    client = _client(student)
    pid = _pay(client, course_id=course.id).data["id"]
    payment = Payment.objects.get(pk=pid)
    fake.succeed(payment)
    fake.status_answer.pop(missing)
    with caplog.at_level("WARNING", logger="apps.payments.services"):
        services.handle_feexpay_webhook({"reference": payment.provider_reference})
    assert Payment.objects.get(pk=pid).status == PaymentStatus.COMPLETED
    assert Enrollment.objects.filter(user=student, course=course).exists()
    assert "without amount or callback_info" in caplog.text


@FEEXPAY
@pytest.mark.parametrize("field, value, reason", [("amount", 1, "AMOUNT_MISMATCH"),
                                                  ("callback_info", "TXN-AUTRE", "REFERENCE_MISMATCH")])
def test_a_success_with_a_wrong_detail_is_refused(student, course, fake, field, value, reason):
    client = _client(student)
    pid = _pay(client, course_id=course.id).data["id"]
    payment = Payment.objects.get(pk=pid)
    fake.succeed(payment)
    fake.status_answer[field] = value
    services.handle_feexpay_webhook({"reference": payment.provider_reference})
    payment.refresh_from_db()
    assert payment.status == PaymentStatus.FAILED and payment.failure_reason == reason
    assert not Enrollment.objects.exists()


@FEEXPAY
def test_an_uncertain_payment_reported_paid_by_feexpay_is_completed(student, course, fake):
    payment = Payment.objects.create(user=student, course=course, amount=5000, provider="feexpay",
                                     provider_reference="ref-x", status=PaymentStatus.FAILED,
                                     failure_reason="UNREACHABLE", transaction_ref="TXN-INCERTAIN")
    fake.status_answer = {"status": "SUCCESSFUL"}
    services.handle_feexpay_webhook({"reference": "ref-x"})
    assert Payment.objects.get(pk=payment.pk).status == PaymentStatus.COMPLETED


@FEEXPAY
def test_feexpay_is_asked_before_the_buyer_lock_is_taken(student, course, fake, monkeypatch):
    client = _client(student)
    _pay(client, course_id=course.id)
    events = []
    status = fake._status
    monkeypatch.setattr(feexpay, "get_status", lambda ref: events.append("feexpay") or status(ref))
    open_payment = services.open_payment
    monkeypatch.setattr(services, "open_payment", lambda *a, **k: events.append("lock") or open_payment(*a, **k))
    assert _pay(client, course_id=course.id).status_code == 200
    assert events == ["feexpay", "lock"]


# --- M6 : valeurs initiales de la date de publication ------------------------ #
def test_publication_dates_migration_tolerates_odd_rows(prof, monkeypatch):
    import importlib
    from types import SimpleNamespace

    from django.apps import apps as django_apps
    from django.db import connection
    from django.db.models.query import QuerySet

    migration = importlib.import_module("apps.content.migrations.0002_cover_and_publication_date")
    published = Content.objects.create(title="Publié", type="article", author=prof)
    shouting = Content.objects.create(title="Écrit en majuscules", type="article", author=prof)
    draft = Content.objects.create(title="Brouillon", type="article", author=prof)
    dated = Content.objects.create(title="Déjà daté", type="article", author=prof)
    odd = Content.objects.create(title="Ligne bizarre", type="article", author=prof)
    keep = timezone.now() - timedelta(days=400)
    Content.objects.filter(pk__in=[published.pk, odd.pk]).update(status="published", published_at=None)
    Content.objects.filter(pk=shouting.pk).update(status=" Published ", published_at=None)
    Content.objects.filter(pk=dated.pk).update(status="published", published_at=keep)

    # One row that cannot be written must not stop the others.
    real_update = QuerySet.update

    def update(queryset, **kwargs):
        if "published_at" in kwargs and queryset.filter(pk=odd.pk).exists():
            raise ValueError("date illisible")
        return real_update(queryset, **kwargs)

    monkeypatch.setattr(QuerySet, "update", update)
    migration.fill_publication_dates(django_apps, SimpleNamespace(connection=connection))
    monkeypatch.undo()

    rows = {c.pk: c for c in Content.objects.all()}
    assert rows[published.pk].published_at == rows[published.pk].updated_at
    assert rows[shouting.pk].published_at is not None
    assert rows[draft.pk].published_at is None
    assert rows[dated.pk].published_at == keep
    assert rows[odd.pk].published_at is None


@FEEXPAY
def test_feexpay_final_expiry_is_not_taken_for_ours(student, course, fake):
    # « EXPIRED » said by FeexPay is final; closed by us, it may still succeed.
    pid = _pay(_client(student), course_id=course.id).data["id"]
    fake.status_answer = {"status": "EXPIRED"}
    services.handle_feexpay_webhook({"reference": Payment.objects.get(pk=pid).provider_reference})
    payment = Payment.objects.get(pk=pid)
    assert payment.status == PaymentStatus.FAILED and not services.may_still_succeed(payment)
    assert services.failure_message(payment.failure_reason) == "Le délai de paiement est dépassé."


# --- Contenu acheté puis dépublié : les acheteurs le gardent ----------------- #
def test_buyers_keep_a_content_unpublished_after_their_purchase(roles, prof, student, premium):
    Payment.objects.create(user=student, content=premium, amount=1500, status=PaymentStatus.COMPLETED,
                           transaction_ref="TXN-ACHETE")
    other = _user("curieux@acathecpa.test", roles["student"], "Sena Dossou")
    failed = _user("echec@acathecpa.test", roles["student"], "Kodjo Mensah")
    Payment.objects.create(user=failed, content=premium, amount=1500, status=PaymentStatus.FAILED,
                           failure_reason="PAYER_NOT_FOUND", transaction_ref="TXN-RATE")
    assert _client(prof).patch(f"{API}/contents/{premium.id}", {"status": "draft"}, format="json").status_code == 200

    # The buyer still reads it, body and media included.
    resp = _client(student).get(f"{API}/contents/{premium.id}")
    assert resp.status_code == 200 and resp.data["requires_payment"] is False
    assert resp.data["media_url"] == "/media/uploads/audio/psaumes.mp3"

    # Everyone else: neither in the list nor by its address.
    for client in (APIClient(), _client(other), _client(failed)):
        resp = client.get(f"{API}/contents/{premium.id}")
        assert resp.status_code == 403 and resp.data["detail"] == "Ce contenu n'est pas publié."
        rows = client.get(f"{API}/contents/").data
        rows = rows["results"] if isinstance(rows, dict) else rows
        assert premium.id not in [r["id"] for r in rows]
    rows = _client(student).get(f"{API}/contents/").data
    rows = rows["results"] if isinstance(rows, dict) else rows
    assert premium.id not in [r["id"] for r in rows]  # the public list shows published posts only
