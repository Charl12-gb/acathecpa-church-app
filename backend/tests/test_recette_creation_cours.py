"""
Recette du 15/12 : création de cours (professeur), téléversements, catalogue.

Messages de téléversement en français clair, formats lus par les formulaires,
« introuvable » en français, contenu d'une section qui change de type, bornes
des quiz, suppression d'un quiz, journal d'audit, recherche du catalogue et
tableau de bord du professeur.
"""
from __future__ import annotations

import pytest
from django.core.management import call_command
from django.test import override_settings
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.courses.models import (
    Category,
    Course,
    CourseLesson,
    CourseSection,
    CourseStatus,
    CourseTest,
    LessonType,
    TestQuestion as Question,
)
from apps.enrollments.models import Enrollment
from apps.permissions.models import Role
from apps.uploads import views as upload_views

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
def prof(roles):
    return _user("prof@acathecpa.test", roles["professor"], name="Aminata Diallo")


@pytest.fixture
def admin(roles):
    return _user("admin@acathecpa.test", roles["admin"], name="Administration")


@pytest.fixture
def student(roles):
    return _user("etudiant@acathecpa.test", roles["student"], name="Koffi Mensah")


@pytest.fixture
def media(tmp_path):
    with override_settings(MEDIA_ROOT=tmp_path):
        yield tmp_path


def _course(prof, **extra):
    extra.setdefault("title", "Introduction à l'Ancien Testament")
    extra.setdefault("status", CourseStatus.DRAFT)
    extra.setdefault("is_free", True)
    return Course.objects.create(instructor=prof, **extra)


# Premiers octets d'une vraie image de chaque format.
IMAGE_HEADS = {
    "png": b"\x89PNG\r\n\x1a\n",
    "jpg": b"\xff\xd8\xff\xe0\x00\x10JFIF\x00",
    "jpeg": b"\xff\xd8\xff\xe1\x00\x18Exif\x00",
    "gif": b"GIF89a",
    "webp": b"RIFF\x24\x00\x00\x00WEBPVP8 ",
    "avif": b"\x00\x00\x00\x1cftypavif\x00\x00\x00\x00avifmif1miaf",
}
SVG = (
    b'<?xml version="1.0" encoding="UTF-8"?>\n'
    b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(document.cookie)</script></svg>'
)


def _upload(user, filename, category=None, size=64, data=None, content_type="application/octet-stream"):
    url = f"{API}/uploads/?filename={filename}" + (f"&category={category}" if category else "")
    if data is None:
        head = IMAGE_HEADS.get(filename.rsplit(".", 1)[-1].lower(), b"")
        data = head + b"x" * max(0, size - len(head))
    return _client(user).generic("POST", url, data=data, content_type=content_type)


# --------------------------------------------------------------------------- #
# 1-2. Téléversements
# --------------------------------------------------------------------------- #
def test_wrong_format_message_names_the_category_and_the_formats(prof, media):
    resp = _upload(prof, "programme.pdf", "image")
    assert resp.status_code == 400
    assert resp.data["detail"] == (
        "Ce type de fichier n'est pas accepté pour une image. "
        "Formats acceptés : PNG, JPG, WebP, GIF, AVIF."
    )


def test_wrong_format_for_a_video_and_a_document(prof, media):
    assert _upload(prof, "cours.mp3", "video").data["detail"] == (
        "Ce type de fichier n'est pas accepté pour une vidéo. "
        "Formats acceptés : MP4, WebM, MOV, M4V, OGG, AVI."
    )
    assert _upload(prof, "notes.exe", "document").data["detail"] == (
        "Ce type de fichier n'est pas accepté pour un document. "
        "Formats acceptés : PDF, DOC, DOCX, PPT, PPTX, XLS, XLSX, TXT."
    )


def test_too_large_file_message_in_french_units(prof, media, monkeypatch):
    monkeypatch.setitem(upload_views.MAX_SIZE_BYTES_BY_CATEGORY, "image", 10 * 1024)
    resp = _upload(prof, "affiche.png", "image", size=11 * 1024)
    assert resp.status_code == 400
    assert resp.data["detail"] == "Fichier trop lourd (11 Ko). Taille maximale pour une image : 10 Ko."
    assert "octets" not in resp.data["detail"]


@pytest.mark.parametrize("size,text", [
    (11534336, "11 Mo"),
    (10485760, "10 Mo"),
    (1572864, "1,5 Mo"),
    (10 * 1024 * 1024 + 1, "10,1 Mo"),  # jamais « 10 Mo » pour un fichier refusé à 10 Mo
    (500 * 1024 * 1024, "500 Mo"),
    (2 * 1024 ** 3, "2 Go"),
    (300, "1 Ko"),
])
def test_human_size(size, text):
    assert upload_views.human_size(size) == text


def test_files_of_unknown_kind_are_refused(prof, media):
    # Sans catégorie : deviné par l'extension, refusé s'il n'est d'aucun type connu.
    resp = _upload(prof, "page.html")
    assert resp.status_code == 400
    assert resp.data["detail"].startswith("Ce type de fichier n'est pas accepté.")
    # Catégorie « other » : n'existe plus (acceptait n'importe quelle extension).
    resp = _upload(prof, "page.html", "other")
    assert resp.status_code == 400
    assert not list(media.rglob("page*"))


def test_extension_guessed_when_no_category(prof, media):
    resp = _upload(prof, "plan.docx")
    assert resp.status_code == 201, resp.data
    assert resp.data["category"] == "document"


def test_students_upload_only_pictures(student, media):
    # Sa photo de profil : oui. Vidéos, sons et documents : réservés aux formateurs.
    assert _upload(student, "photo.png", "image").status_code == 201
    for filename, category in (("film.mp4", "video"), ("cours.pdf", None), ("chant.mp3", "audio")):
        resp = _upload(student, filename, category)
        assert resp.status_code == 403, filename
        assert "téléverser" in resp.data["detail"]
    assert not list(media.rglob("film*"))


def test_upload_rules_are_the_server_list(prof):
    resp = _client(prof).get(f"{API}/uploads/rules")
    assert resp.status_code == 200
    rules = resp.data
    assert set(rules) == {"image", "video", "audio", "document"}
    for category, rule in rules.items():
        assert set(rule["extensions"]) == upload_views.ALLOWED_EXTENSIONS[category]
        assert rule["max_size"] == upload_views.MAX_SIZE_BYTES_BY_CATEGORY[category]
    assert rules["image"]["formats"] == "PNG, JPG, WebP, GIF, AVIF"
    assert "svg" not in rules["image"]["extensions"]
    assert rules["image"]["max_size_label"] == "10 Mo"
    assert rules["video"]["formats"] == "MP4, WebM, MOV, M4V, OGG, AVI"
    assert rules["video"]["max_size_label"] == "500 Mo"
    assert {"doc", "docx", "pdf"} <= set(rules["document"]["extensions"])
    assert _client().get(f"{API}/uploads/rules").status_code == 401


# Pas de SVG ni de page web : ouverts depuis le domaine de l'API, ils pourraient
# exécuter un script (faille XSS stockée). Tout compte peut envoyer une image.
def test_svg_is_refused(student, prof, media):
    for user in (student, prof):
        resp = _upload(user, "logo.svg", "image", data=SVG)
        assert resp.status_code == 400
        assert resp.data["detail"] == (
            "Ce type de fichier n'est pas accepté pour une image. "
            "Formats acceptés : PNG, JPG, WebP, GIF, AVIF."
        )
        # Sans catégorie : le SVG n'est d'aucun type accepté.
        resp = _upload(user, "logo.svg", data=SVG)
        assert resp.status_code == 400
        assert resp.data["detail"].startswith("Ce type de fichier n'est pas accepté.")
    # Annoncé comme SVG par le navigateur, même sous un nom en .png.
    resp = _upload(student, "photo.png", "image", content_type="image/svg+xml")
    assert resp.status_code == 400
    assert "Formats acceptés : PNG, JPG, WebP, GIF, AVIF." in resp.data["detail"]
    assert not list(media.rglob("*.svg")) and not list(media.rglob("photo*"))


@pytest.mark.parametrize("data", [
    SVG,
    b"\xef\xbb\xbf  <svg xmlns='http://www.w3.org/2000/svg' onload='alert(1)'/>",
    b"<!DOCTYPE html><html><body><script>alert(1)</script></body></html>",
    b"x" * 64,  # ni image ni page : refusé aussi
])
def test_fake_png_containing_svg_is_refused(student, media, data):
    resp = _upload(student, "photo.png", "image", data=data)
    assert resp.status_code == 400
    assert resp.data["detail"] == (
        "Ce fichier n'est pas une vraie image : son contenu ne correspond à aucun format "
        "accepté (PNG, JPG, WebP, GIF, AVIF). Choisissez une autre image."
    )
    assert not list(media.rglob("photo*"))


def test_fake_png_sent_by_a_classic_form_is_refused(student, media):
    from django.core.files.uploadedfile import SimpleUploadedFile

    fake = SimpleUploadedFile("photo.png", SVG, content_type="image/png")
    resp = _client(student).post(f"{API}/uploads/", {"file": fake, "category": "image"}, format="multipart")
    assert resp.status_code == 400
    assert resp.data["detail"].startswith("Ce fichier n'est pas une vraie image")
    real = SimpleUploadedFile("photo.png", IMAGE_HEADS["png"] + b"x" * 64, content_type="image/png")
    resp = _client(student).post(f"{API}/uploads/", {"file": real, "category": "image"}, format="multipart")
    assert resp.status_code == 201, resp.data
    stored = media / resp.data["url"].split("/media/", 1)[1]
    assert stored.read_bytes() == IMAGE_HEADS["png"] + b"x" * 64  # le fichier est enregistré en entier


@pytest.mark.parametrize("filename", ["photo.png", "photo.jpg", "photo.jpeg", "photo.gif", "photo.webp", "photo.avif"])
def test_real_pictures_are_accepted(student, media, filename):
    resp = _upload(student, filename, "image")
    assert resp.status_code == 201, resp.data


def test_picture_with_the_wrong_extension_is_still_a_picture(student, media):
    # Une vraie photo JPG nommée .png (fréquent après un téléchargement) reste acceptée.
    resp = _upload(student, "photo.png", "image", data=IMAGE_HEADS["jpg"] + b"x" * 64)
    assert resp.status_code == 201, resp.data


def test_web_page_renamed_as_a_document_is_refused(prof, media):
    resp = _upload(prof, "notes.txt", "document", data=b"\n <html><script>alert(1)</script></html>")
    assert resp.status_code == 400
    assert resp.data["detail"] == (
        "Le contenu de ce fichier n'est pas accepté (page web ou dessin SVG). Choisissez un autre fichier."
    )
    resp = _upload(prof, "cours.pdf", "document", data=SVG)
    assert resp.status_code == 400
    assert not list(media.rglob("notes*")) and not list(media.rglob("cours*"))
    # Un texte ordinaire, même avec des chevrons, passe.
    assert _upload(prof, "notes.txt", "document", data="Leçon 1 : <Genèse> et l'Exode".encode()).status_code == 201


HTML_STARTS = [
    b"<div onmouseover='alert(1)'>", b"<a href='javascript:alert(1)'>x</a>", b"<p>Bonjour</p>",
    b"<style>body{}</style>", b"<title>x</title>", b"<table><tr><td>", b"<iframe src=x>",
    b"<object data=x>", b"<embed src=x>", b"<body onload=alert(1)>", b"<head>", b"<meta charset=utf-8>",
    b"<link rel=import>", b"<form action=x>", b"<img src=x onerror=alert(1)>", b"<!-- -->",
    b"<?php echo 1; ?>", b"</p><script>", b"<DIV>", b"\xef\xbb\xbf \n\t<div>",
    "<div>".encode("utf-16"),  # avec BOM UTF-16
]


@pytest.mark.parametrize("filename,category", [
    ("notes.txt", "document"), ("cours.pdf", "document"), ("plan.docx", "document"),
    ("chant.mp3", "audio"), ("film.mp4", "video"),
])
@pytest.mark.parametrize("data", HTML_STARTS)
def test_any_html_disguised_as_a_document_sound_or_video_is_refused(prof, media, filename, category, data):
    resp = _upload(prof, filename, category, data=data + b" " * 32)
    assert resp.status_code == 400, data
    assert resp.data["detail"].startswith("Le contenu de ce fichier n'est pas accepté")
    assert not list(media.rglob(filename.split(".")[0] + "*"))


@pytest.mark.parametrize("filename,category,data", [
    ("cours.pdf", "document", b"%PDF-1.7\n%\xe2\xe3\xcf\xd3"),
    ("plan.docx", "document", b"PK\x03\x04\x14\x00\x06\x00"),
    ("plan.doc", "document", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"),
    ("notes.txt", "document", "Leçon 1 : <Genèse> et l'Exode".encode()),
    ("notes.txt", "document", b"< 5 ans : gratuit ; <3"),  # « < » sans lettre derrière : du texte
    ("chant.mp3", "audio", b"ID3\x04\x00\x00\x00\x00\x00\x00"),
    ("chant.mp3", "audio", b"\xff\xfb\x90\x64\x00"),
    ("chant.wav", "audio", b"RIFF\x24\x00\x00\x00WAVEfmt "),
    ("chant.ogg", "audio", b"OggS\x00\x02\x00\x00"),
    ("chant.flac", "audio", b"fLaC\x00\x00\x00\x22"),
    ("film.mp4", "video", b"\x00\x00\x00\x20ftypisom\x00\x00\x02\x00"),
    ("film.webm", "video", b"\x1aE\xdf\xa3\x9fB\x86\x81"),
    ("film.avi", "video", b"RIFF\x24\x00\x00\x00AVI LIST"),
])
def test_real_documents_sounds_and_videos_are_accepted(prof, media, filename, category, data):
    resp = _upload(prof, filename, category, data=data + b"\x00" * 64)
    assert resp.status_code == 201, resp.data


# --------------------------------------------------------------------------- #
# 3. Formation introuvable
# --------------------------------------------------------------------------- #
def test_missing_course_section_and_quiz_answer_in_french(prof):
    client = _client(prof)
    resp = client.get(f"{API}/courses/999999")
    assert resp.status_code == 404
    assert resp.data["detail"] == "Ce cours est introuvable : il a peut-être été supprimé."
    assert "matches" not in str(resp.data)
    assert "introuvable" in client.put(f"{API}/courses/sections/999999", {"title": "x"}, format="json").data["detail"]
    assert "introuvable" in client.get(f"{API}/courses/tests/999999").data["detail"]
    assert "introuvable" in client.delete(f"{API}/courses/lessons/999999").data["detail"]
    assert "introuvable" in client.delete(f"{API}/courses/questions/999999").data["detail"]


def test_unpublished_course_is_missing_for_the_public(prof):
    course = _course(prof)
    resp = _client().get(f"{API}/courses/{course.id}")
    assert resp.status_code == 404
    assert resp.data["detail"] == "Ce cours est introuvable : il a peut-être été supprimé."


# --------------------------------------------------------------------------- #
# 4. Une section qui change de type ne garde pas l'ancien contenu
# --------------------------------------------------------------------------- #
VIDEO = "http://testserver/media/uploads/video/intro-abc.mp4"


def test_section_type_change_clears_the_former_content(prof):
    course = _course(prof)
    client = _client(prof)
    section = client.post(f"{API}/courses/{course.id}/sections/", {
        "title": "Les prophètes", "order": 0, "content_type": "text", "text_content": "<p>Ésaïe</p>",
    }, format="json").data
    assert section["text_content"] == "<p>Ésaïe</p>"

    # Texte → vidéo : le texte disparaît (le formulaire n'envoie que la vidéo).
    resp = client.put(f"{API}/courses/sections/{section['id']}", {
        "title": "Les prophètes", "order": 0, "content_type": "video", "video_url": VIDEO,
    }, format="json")
    assert resp.status_code == 200, resp.data
    stored = CourseSection.objects.get(pk=section["id"])
    assert stored.video_url == VIDEO and stored.text_content is None

    # Vidéo → texte : la vidéo disparaît.
    client.put(f"{API}/courses/sections/{section['id']}", {
        "title": "Les prophètes", "order": 0, "content_type": "text", "text_content": "<p>Jérémie</p>",
    }, format="json")
    stored.refresh_from_db()
    assert stored.video_url is None and stored.text_content == "<p>Jérémie</p>"

    # Vers « quiz » : ni texte ni vidéo.
    client.patch(f"{API}/courses/sections/{section['id']}", {"content_type": "quiz"}, format="json")
    stored.refresh_from_db()
    assert stored.video_url is None and stored.text_content is None


def test_section_type_change_keeps_its_quiz(prof):
    course = _course(prof)
    section = CourseSection.objects.create(course=course, title="S", order=0, content_type="quiz")
    test = CourseTest.objects.create(section=section, title="Quiz")
    _client(prof).put(f"{API}/courses/sections/{section.id}", {
        "title": "S", "order": 0, "content_type": "text", "text_content": "<p>Intro</p>",
    }, format="json")
    assert CourseTest.objects.filter(pk=test.pk).exists()


def test_new_section_without_type_keeps_its_text(prof):
    course = _course(prof)
    resp = _client(prof).post(f"{API}/courses/{course.id}/sections/", {
        "title": "Intro", "order": 0, "text_content": "<p>Bienvenue</p>",
    }, format="json")
    assert resp.status_code == 201
    assert resp.data["text_content"] == "<p>Bienvenue</p>"


def test_lesson_type_change_clears_the_former_content(prof):
    section = CourseSection.objects.create(course=_course(prof), title="S", order=0)
    lesson = CourseLesson.objects.create(
        section=section, title="L", type=LessonType.VIDEO,
        video_url="https://youtu.be/Qm7lKsWbPDk",
    )
    client = _client(prof)
    client.put(f"{API}/courses/lessons/{lesson.id}", {
        "title": "L", "type": "text", "content_body": "<p>Lecture</p>",
        "video_url": "https://youtu.be/Qm7lKsWbPDk",
    }, format="json")
    lesson.refresh_from_db()
    assert lesson.video_url is None and lesson.content_body == "<p>Lecture</p>"

    client.put(f"{API}/courses/lessons/{lesson.id}", {
        "title": "L", "type": "video", "video_url": "https://youtu.be/Qm7lKsWbPDk",
    }, format="json")
    lesson.refresh_from_db()
    assert lesson.content_body is None and lesson.video_url == "https://youtu.be/Qm7lKsWbPDk"


# --------------------------------------------------------------------------- #
# 8. Message d'un lien de leçon : pas de « téléversez »
# --------------------------------------------------------------------------- #
def test_lesson_link_message_does_not_offer_an_upload(prof):
    section = CourseSection.objects.create(course=_course(prof), title="S", order=0)
    client = _client(prof)
    for url in ("pas-une-url", "https://exemple.com/video.mp4", "https://www.youtube.com/"):
        resp = client.post(f"{API}/courses/sections/{section.id}/lessons/", {
            "title": "Vidéo", "type": "video", "video_url": url,
        }, format="json")
        assert resp.status_code == 400
        message = str(resp.data["video_url"][0])
        assert "télévers" not in message.lower(), message
        assert "YouTube" in message
    # Une section, elle, peut recevoir une vidéo téléversée.
    resp = client.put(f"{API}/courses/sections/{section.id}", {
        "title": "S", "order": 0, "content_type": "video", "video_url": "pas-une-url",
    }, format="json")
    assert "Téléversez la vidéo" in str(resp.data["video_url"][0])


# --------------------------------------------------------------------------- #
# 12. Bornes des quiz
# --------------------------------------------------------------------------- #
@pytest.fixture
def section(prof):
    return CourseSection.objects.create(course=_course(prof), title="S", order=0)


@pytest.mark.parametrize("field,value,message", [
    ("passing_score", 101, "Le score minimum doit être compris entre 0 et 100 %."),
    ("passing_score", -1, "Le score minimum doit être compris entre 0 et 100 %."),
    ("max_attempts", 0, "Le nombre de tentatives doit être d'au moins 1"),
    ("max_attempts", -2, "Le nombre de tentatives doit être d'au moins 1"),
    ("duration_minutes", 0, "La durée doit être d'au moins 1 minute"),
    ("duration_minutes", -30, "La durée doit être d'au moins 1 minute"),
])
def test_quiz_bounds_on_create_and_update(prof, section, field, value, message):
    client = _client(prof)
    resp = client.post(f"{API}/courses/sections/{section.id}/tests/", {"title": "Quiz", field: value}, format="json")
    assert resp.status_code == 400
    assert str(resp.data[field][0]).startswith(message)
    assert not CourseTest.objects.filter(section=section).exists()

    test = CourseTest.objects.create(section=section, title="Quiz")
    resp = client.put(f"{API}/courses/tests/{test.id}", {"title": "Quiz", field: value}, format="json")
    assert resp.status_code == 400
    assert str(resp.data[field][0]).startswith(message)


def test_quiz_keeps_zero_score_and_empty_limits(prof, section):
    client = _client(prof)
    resp = client.post(f"{API}/courses/sections/{section.id}/tests/", {
        "title": "Quiz", "passing_score": 0, "max_attempts": None, "duration_minutes": None,
    }, format="json")
    assert resp.status_code == 201, resp.data
    data = client.get(f"{API}/courses/tests/{resp.data['id']}").data
    assert data["passing_score"] == 0
    assert data["max_attempts"] is None  # tentatives illimitées
    assert data["duration_minutes"] is None  # pas de limite de temps

    resp = client.put(f"{API}/courses/tests/{data['id']}", {
        "title": "Quiz", "passing_score": 100, "max_attempts": 1, "duration_minutes": 1,
    }, format="json")
    assert resp.status_code == 200
    assert (resp.data["passing_score"], resp.data["max_attempts"], resp.data["duration_minutes"]) == (100, 1, 1)


# --------------------------------------------------------------------------- #
# 13. Supprimer un quiz : la progression des inscrits est recalculée
# --------------------------------------------------------------------------- #
def test_deleting_a_quiz_updates_the_students_progress(prof, student):
    course = _course(prof, status=CourseStatus.PUBLISHED)
    section = CourseSection.objects.create(course=course, title="S", order=0)
    lesson = CourseLesson.objects.create(section=section, title="L", type=LessonType.TEXT)
    test = CourseTest.objects.create(section=section, title="Quiz")
    Question.objects.create(test=test, question_text="?", options=[
        {"text": "Vrai", "is_correct": True}, {"text": "Faux", "is_correct": False},
    ])
    enrollment = Enrollment.objects.create(
        user=student, course=course, completed_lessons=[lesson.id], progress_percentage=50.0,
    )

    assert _client(student).delete(f"{API}/courses/tests/{test.id}").status_code == 403
    resp = _client(prof).delete(f"{API}/courses/tests/{test.id}")
    assert resp.status_code == 204
    assert not CourseTest.objects.filter(pk=test.pk).exists()
    enrollment.refresh_from_db()
    assert enrollment.progress_percentage == 100.0


# --------------------------------------------------------------------------- #
# 23. Recherche du catalogue
# --------------------------------------------------------------------------- #
def test_catalogue_search_covers_description_category_and_trainer(prof, roles):
    other = _user("autre@acathecpa.test", roles["professor"], name="Jean Houngbo")
    target = _course(prof, title="Les Psaumes", status=CourseStatus.PUBLISHED,
                     short_description="Prier avec David", description="Lecture des cantiques",
                     category="Livres poétiques")
    _course(other, title="Histoire de l'Église", status=CourseStatus.PUBLISHED, category="Histoire")
    client = _client()
    for term in ("psaumes", "David", "cantiques", "poétiques", "Aminata", "Diallo"):
        ids = [c["id"] for c in client.get(f"{API}/courses/", {"search": term}).data]
        assert ids == [target.id], term


# --------------------------------------------------------------------------- #
# 24-25. Journal d'audit et catégories
# --------------------------------------------------------------------------- #
def test_professor_publication_unpublication_and_deletion_are_logged(prof):
    course = _course(prof)
    section = CourseSection.objects.create(course=course, title="S", order=0)
    CourseLesson.objects.create(section=section, title="L", type=LessonType.TEXT)
    client = _client(prof)

    assert client.post(f"{API}/courses/{course.id}/publish").status_code == 200
    entry = AuditLog.objects.get(action="course.status_changed")
    assert entry.actor_email == prof.email and entry.target_id == str(course.id)
    assert entry.details == {"old": "draft", "new": "published"}

    assert client.put(f"{API}/courses/{course.id}", {"status": "draft"}, format="json").status_code == 200
    last = AuditLog.objects.filter(action="course.status_changed").first()
    assert last.details == {"old": "published", "new": "draft"}

    # Un simple enregistrement sans changement de statut n'est pas journalisé.
    client.put(f"{API}/courses/{course.id}", {"title": "Nouveau titre"}, format="json")
    assert AuditLog.objects.filter(action="course.status_changed").count() == 2

    assert client.delete(f"{API}/courses/{course.id}").status_code == 204
    deleted = AuditLog.objects.get(action="course.deleted")
    assert deleted.target_label == "Nouveau titre"
    assert deleted.details == {"instructor": prof.email}


def test_categories_are_logged(admin, prof):
    client = _client(admin)
    created = client.post(f"{API}/categories/", {"name": "Théologie pratique"}, format="json")
    assert created.status_code == 201
    entry = AuditLog.objects.get(action="category.created")
    assert entry.target_label == "Théologie pratique" and entry.actor_email == admin.email

    course = _course(prof, category="Théologie pratique")
    resp = client.put(f"{API}/categories/{created.data['id']}",
                      {"name": "Théologie appliquée", "is_active": False}, format="json")
    assert resp.status_code == 200
    course.refresh_from_db()
    assert course.category == "Théologie appliquée"
    entry = AuditLog.objects.get(action="category.updated")
    assert entry.details["changes"] == {
        "Nom": {"old": "Théologie pratique", "new": "Théologie appliquée"},
        "Visible dans le catalogue": {"old": "oui", "new": "non"},
    }

    # Refus (catégorie utilisée) : rien n'est journalisé.
    assert client.delete(f"{API}/categories/{created.data['id']}").status_code == 409
    assert not AuditLog.objects.filter(action="category.deleted").exists()
    course.delete()
    assert client.delete(f"{API}/categories/{created.data['id']}").status_code == 204
    assert AuditLog.objects.get(action="category.deleted").target_label == "Théologie appliquée"


def test_category_messages_in_french(admin, prof):
    Category.objects.create(name="Homilétique")
    client = _client(admin)
    resp = client.post(f"{API}/categories/", {"name": "homilétique"}, format="json")
    assert resp.status_code == 400
    assert resp.data["name"] == ["Une catégorie porte déjà ce nom."]
    resp = client.post(f"{API}/categories/", {"name": "   "}, format="json")
    assert resp.data["name"] == ["Indiquez le nom de la catégorie."]
    resp = client.get(f"{API}/categories/999999")
    assert resp.status_code == 404
    assert resp.data["detail"].startswith("Cette catégorie est introuvable")
    # Seule l'administration gère les catégories.
    assert _client(prof).post(f"{API}/categories/", {"name": "Autre"}, format="json").status_code == 403


def test_category_name_is_tidied(admin):
    resp = _client(admin).post(f"{API}/categories/", {"name": "  Missiologie   urbaine "}, format="json")
    assert resp.status_code == 201
    assert resp.data["name"] == "Missiologie urbaine"


# --------------------------------------------------------------------------- #
# 14-17. Tableau de bord du professeur
# --------------------------------------------------------------------------- #
def test_dashboard_published_courses_have_their_image(prof):
    course = _course(prof, status=CourseStatus.PUBLISHED,
                     image_url="http://testserver/media/uploads/image/psaumes.png")
    _course(prof, title="Sans image", status=CourseStatus.PUBLISHED)
    data = _client(prof).get(f"{API}/professors/dashboard/published-courses").data
    images = {c["id"]: c["image_url"] for c in data}
    assert images[course.id] == "http://testserver/media/uploads/image/psaumes.png"
    assert None in images.values()


def test_dashboard_activities_in_neutral_french(prof, student):
    course = _course(prof, status=CourseStatus.PUBLISHED)
    Enrollment.objects.create(user=student, course=course, test_attempts=[
        {"test_id": 1, "score": 100.0, "passed": True, "attempted_at": "2026-12-14T10:00:00+00:00"},
        {"test_id": 1, "score": 72.5, "passed": False, "attempted_at": "2026-12-14T09:00:00+00:00"},
    ])
    contents = [a["content"] for a in _client(prof).get(f"{API}/professors/dashboard/recent-activities").data]
    assert "Inscription au cours" in contents
    assert "Quiz réussi (100 %)" in contents
    assert "Quiz échoué (72,5 %)" in contents
    assert not any("inscrit" in c or "100.0" in c for c in contents)
