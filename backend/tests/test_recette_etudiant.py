"""Recette du parcours étudiant (15/12) : inscription, désinscription, quiz
(réponses libres, chronomètre tenu par l'API, tentative accordée), dernière
activité, page Étudiants du formateur et chiffres."""
from __future__ import annotations

from datetime import timedelta
from unittest import mock

import pytest
from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.courses.models import (
    Course,
    CourseLesson,
    CourseSection,
    CourseStatus,
    CourseTest,
    LessonType,
    TestQuestion as Question,
)
from apps.courses.services import course_students, with_instructor_metrics
from apps.enrollments.models import Enrollment
from apps.permissions.models import Role
from apps.student_dashboard import services as dashboard

API = "/api/v1"
pytestmark = pytest.mark.django_db


# --------------------------------------------------------------------------- #
# Fixtures
# --------------------------------------------------------------------------- #
@pytest.fixture
def roles(db):
    call_command("seed_permissions", verbosity=0)
    return {r.name: r for r in Role.objects.all()}


def _user(email, role, name=None):
    user = User(email=email, name=name or email.split("@")[0].title(), role=role, email_verified=True)
    user.set_password("Password123!")
    user.save()
    return user


def _client(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


@pytest.fixture
def prof(roles):
    return _user("prof.agbo@acathecpa.test", roles["professor"], "Pasteur Agbo")


@pytest.fixture
def etudiante(roles):
    return _user("afi.dossou@acathecpa.test", roles["student"], "Afi Dossou")


@pytest.fixture
def cours(prof):
    """Cours gratuit : une leçon, un quiz minuté (10 min, 1 tentative) avec une
    question à choix (2 points) et une question ouverte."""
    course = Course.objects.create(
        title="Introduction à l'Ancien Testament", instructor=prof,
        status=CourseStatus.PUBLISHED, is_free=True, price=0,
    )
    section = CourseSection.objects.create(course=course, title="Le Pentateuque", order=1)
    lesson = CourseLesson.objects.create(section=section, title="La Genèse", type=LessonType.TEXT, order=1)
    quiz = CourseTest.objects.create(
        section=section, title="Quiz Pentateuque", duration_minutes=10, max_attempts=1, passing_score=50,
    )
    choix = Question.objects.create(
        test=quiz, question_text="Combien de livres compte le Pentateuque ?", points=2,
        options=[{"text": "Cinq", "is_correct": True}, {"text": "Sept", "is_correct": False}],
    )
    ouverte = Question.objects.create(
        test=quiz, question_text="Que retenez-vous de l'alliance avec Abraham ?",
        question_type="essay", points=1, options=[],
    )
    return {"course": course, "section": section, "lesson": lesson, "quiz": quiz,
            "choix": choix, "ouverte": ouverte}


def _enroll(client, course):
    return client.post(f"{API}/courses/{course.id}/enroll")


def _url(c, action):
    return f"{API}/courses/{c['course'].id}/tests/{c['quiz'].id}/{action}"


def _answers(c, choice=0, text="Dieu tient sa promesse."):
    return {"answers": [
        {"question_id": c["choix"].id, "answer": choice},
        {"question_id": c["ouverte"].id, "answer": text},
    ]}


def _at(moment):
    return mock.patch("django.utils.timezone.now", return_value=moment)


# --------------------------------------------------------------------------- #
# Inscription : messages en français, droits
# --------------------------------------------------------------------------- #
def test_messages_d_inscription_en_francais(roles, etudiante, prof, cours):
    client = _client(etudiante)
    brouillon = Course.objects.create(title="Brouillon", instructor=prof, status=CourseStatus.DRAFT, is_free=True)
    payant = Course.objects.create(title="Payant", instructor=prof, status=CourseStatus.PUBLISHED, price=15000)

    assert _enroll(client, brouillon).data["detail"] == (
        "Cette formation n'est pas ouverte aux inscriptions pour le moment.")
    resp = _enroll(client, payant)
    assert resp.status_code == 402
    assert resp.data["detail"] == "Cette formation est payante : réglez-la pour vous inscrire."
    assert _enroll(client, cours["course"]).status_code == 201
    assert _enroll(client, cours["course"]).data["detail"] == "Vous êtes déjà inscrit à cette formation."
    resp = client.post(f"{API}/courses/999999/enroll")
    assert resp.status_code == 404
    assert resp.data["detail"] == "Cette formation n'existe pas ou n'est plus disponible."


def test_droits_d_inscription(roles, etudiante, prof):
    assert _client(etudiante).get(f"{API}/courses/me/enrollment-rights").data == {
        "can_enroll": True, "can_unenroll": True}
    # Par défaut, un professeur n'a pas la permission de s'inscrire : pas de bouton.
    assert _client(prof).get(f"{API}/courses/me/enrollment-rights").data == {
        "can_enroll": False, "can_unenroll": False}
    assert APIClient().get(f"{API}/courses/me/enrollment-rights").status_code == 401


def test_desinscription_d_une_formation_gratuite_seulement(roles, etudiante, prof, cours):
    client = _client(etudiante)
    _enroll(client, cours["course"])
    client.post(f"{API}/courses/{cours['course'].id}/lessons/{cours['lesson'].id}/complete")

    resp = client.post(f"{API}/courses/{cours['course'].id}/unenroll")
    assert resp.status_code == 200
    assert resp.data["detail"] == "Vous êtes désinscrit de cette formation."
    assert not Enrollment.objects.filter(user=etudiante).exists()  # progression effacée

    payant = Course.objects.create(title="Payant", instructor=prof, status=CourseStatus.PUBLISHED, price=15000)
    Enrollment.objects.create(user=etudiante, course=payant)
    resp = client.post(f"{API}/courses/{payant.id}/unenroll")
    assert resp.status_code == 403
    assert "contactez l'académie" in resp.data["detail"]
    assert Enrollment.objects.filter(user=etudiante, course=payant).exists()


# --------------------------------------------------------------------------- #
# Dernière activité et cours suivis
# --------------------------------------------------------------------------- #
def test_derniere_activite_tient_compte_des_lecons(roles, etudiante, cours):
    client = _client(etudiante)
    debut = timezone.now() - timedelta(days=3)
    with _at(debut):
        _enroll(client, cours["course"])
    plus_tard = debut + timedelta(days=2)
    with _at(plus_tard):
        client.post(f"{API}/courses/{cours['course'].id}/lessons/{cours['lesson'].id}/complete")

    row = dashboard.get_enrolled_courses(etudiante)[0]
    assert row["last_activity_timestamp"] == plus_tard.isoformat()
    assert row["completed"] is False
    assert course_students(cours["course"])[0]["last_activity"] == plus_tard.isoformat()

    # « Mes cours » : l'activité de l'étudiant, pas la date de modification du cours.
    data = client.get(f"{API}/courses/me/enrolled").data[0]
    assert data["enrollment"]["last_activity_at"] == plus_tard.isoformat()
    assert data["enrollment"]["certificate_id"] is None
    assert data["progress"] == data["enrollment"]["progress_percentage"]


def test_tableau_de_bord_trie_par_activite_et_signale_les_cours_termines(roles, etudiante, prof, cours):
    autre = Course.objects.create(title="Homilétique", instructor=prof, status=CourseStatus.PUBLISHED, is_free=True)
    now = timezone.now()
    Enrollment.objects.create(user=etudiante, course=cours["course"], last_activity_at=now - timedelta(days=5))
    Enrollment.objects.create(user=etudiante, course=autre, progress_percentage=100.0,
                              completed_at=now - timedelta(days=1), last_activity_at=now - timedelta(days=1))
    rows = dashboard.get_enrolled_courses(etudiante)
    assert [(r["title"], r["completed"]) for r in rows] == [
        ("Homilétique", True), ("Introduction à l'Ancien Testament", False)]


# --------------------------------------------------------------------------- #
# Quiz : réponses libres, « votre réponse », chronomètre
# --------------------------------------------------------------------------- #
def test_reponse_libre_enregistree_et_non_notee(roles, etudiante, cours):
    client = _client(etudiante)
    _enroll(client, cours["course"])
    assert client.post(_url(cours, "start")).status_code == 200
    resp = client.post(_url(cours, "attempt"), _answers(cours, choice=1), format="json")
    assert resp.status_code == 200
    attempt = resp.data["test_attempts"][-1]
    # Seule la question à choix est notée : 0/2, la réponse libre est gardée à part.
    assert (attempt["points_earned"], attempt["points_possible"], attempt["passed"]) == (0, 2, False)
    assert attempt["open_answers"] == [
        {"question_id": cours["ouverte"].id, "answer": "Dieu tient sa promesse."}]
    # « (votre réponse) » : l'option choisie reste connue après un rechargement.
    assert attempt["questions_summary"] == [
        {"question_id": cours["choix"].id, "is_correct": False, "points_earned": 0, "chosen_option": 1}]

    # Le formateur lit la réponse dans la page Étudiants du cours.
    detail = course_students(cours["course"])[0]["quizzes"][0]["attempt_details"][0]
    assert detail["open_answers"] == [{
        "question_id": cours["ouverte"].id,
        "question_text": "Que retenez-vous de l'alliance avec Abraham ?",
        "answer": "Dieu tient sa promesse.",
    }]


def test_quiz_uniquement_ouvert_reussi_des_l_envoi(roles, etudiante, prof):
    course = Course.objects.create(title="Méditation", instructor=prof, status=CourseStatus.PUBLISHED, is_free=True)
    section = CourseSection.objects.create(course=course, title="Psaumes", order=1)
    quiz = CourseTest.objects.create(section=section, title="Réflexion", max_attempts=1)
    q = Question.objects.create(test=quiz, question_text="Votre psaume préféré ?", question_type="essay", options=[])
    client = _client(etudiante)
    _enroll(client, course)
    resp = client.post(f"{API}/courses/{course.id}/tests/{quiz.id}/attempt",
                       {"answers": [{"question_id": q.id, "answer": "Le psaume 23"}]}, format="json")
    attempt = resp.data["test_attempts"][-1]
    assert attempt["passed"] is True
    assert resp.data["progress_percentage"] == 100.0


def test_rechargement_reprend_le_meme_compte_a_rebours(roles, etudiante, cours):
    client = _client(etudiante)
    _enroll(client, cours["course"])
    depart = timezone.now()
    with _at(depart):
        first = client.post(_url(cours, "start")).data
    assert first["remaining_seconds"] == 600 and first["in_progress"] is True

    # Rechargement 4 minutes plus tard : même départ, pas de nouvelle tentative.
    with _at(depart + timedelta(minutes=4)):
        again = client.post(_url(cours, "start")).data
        progress = client.get(f"{API}/courses/{cours['course'].id}/me/progress").data
    assert again["started_at"] == first["started_at"]
    assert again["remaining_seconds"] == 360
    assert progress["test_attempts"] == []
    assert progress["quizzes_in_progress"][str(cours["quiz"].id)]["remaining_seconds"] == 360


def test_quiz_minute_sans_depart_refuse(roles, etudiante, cours):
    client = _client(etudiante)
    _enroll(client, cours["course"])
    resp = client.post(_url(cours, "attempt"), _answers(cours), format="json")
    assert resp.status_code == 400
    assert resp.data["detail"] == "Commencez le quiz avant d'envoyer vos réponses."


def test_envoi_dans_la_marge_accepte(roles, etudiante, cours):
    client = _client(etudiante)
    _enroll(client, cours["course"])
    depart = timezone.now()
    with _at(depart):
        client.post(_url(cours, "start"))
    with _at(depart + timedelta(minutes=10, seconds=25)):
        resp = client.post(_url(cours, "attempt"), _answers(cours), format="json")
    attempt = resp.data["test_attempts"][-1]
    assert attempt["passed"] is True and "timed_out" not in attempt


def test_envoi_apres_la_limite_compte_les_reponses_recues_a_temps(roles, etudiante, cours):
    client = _client(etudiante)
    _enroll(client, cours["course"])
    depart = timezone.now()
    with _at(depart):
        client.post(_url(cours, "start"))
    # Brouillon enregistré à temps : mauvaise réponse.
    with _at(depart + timedelta(minutes=5)):
        assert client.put(_url(cours, "draft"), _answers(cours, choice=1, text="Brouillon"),
                          format="json").status_code == 200
    # Envoi trop tard avec la bonne réponse : non prise en compte.
    with _at(depart + timedelta(minutes=11)):
        resp = client.post(_url(cours, "attempt"), _answers(cours, choice=0), format="json")
    assert resp.status_code == 200
    attempt = resp.data["test_attempts"][-1]
    assert attempt["timed_out"] is True and attempt["passed"] is False
    assert attempt["questions_summary"][0]["chosen_option"] == 1
    assert attempt["open_answers"][0]["answer"] == "Brouillon"
    assert attempt["attempted_at"] == (depart + timedelta(minutes=10)).isoformat()

    # Une seule tentative : c'était la dernière.
    with _at(depart + timedelta(minutes=12)):
        resp = client.post(_url(cours, "start"))
    assert resp.status_code == 400
    assert resp.data["detail"] == (
        "Vous avez utilisé toutes vos tentatives. Contactez votre formateur : "
        "il peut vous en accorder une de plus.")


def test_quiz_abandonne_compte_une_fois_le_temps_ecoule(roles, etudiante, cours):
    client = _client(etudiante)
    _enroll(client, cours["course"])
    depart = timezone.now()
    with _at(depart):
        client.post(_url(cours, "start"))
    # Brouillon après la limite : refusé.
    with _at(depart + timedelta(minutes=11)):
        resp = client.put(_url(cours, "draft"), _answers(cours), format="json")
        assert resp.status_code == 400
        progress = client.get(f"{API}/courses/{cours['course'].id}/me/progress").data
    assert progress["quizzes_in_progress"] == {}
    attempt = progress["test_attempts"][-1]
    assert (attempt["score"], attempt["timed_out"]) == (0, True)
    # Reprise demandée par la page : pas de nouvelle tentative commencée en douce.
    with _at(depart + timedelta(minutes=12)):
        resp = client.post(_url(cours, "start"), {"resume": True}, format="json")
    assert resp.status_code == 409
    assert Enrollment.objects.get(user=etudiante).quizzes_in_progress == {}
    # Envoi après coup : refusé avec un message clair.
    with _at(depart + timedelta(minutes=12)):
        resp = client.post(_url(cours, "attempt"), _answers(cours), format="json")
    assert resp.status_code == 400 and "temps de ce quiz est écoulé" in resp.data["detail"]


def test_correction_fermee_pendant_une_tentative(roles, etudiante, cours):
    client = _client(etudiante)
    _enroll(client, cours["course"])
    client.post(_url(cours, "start"))
    assert client.get(_url(cours, "correction")).status_code == 403


# --------------------------------------------------------------------------- #
# Tentative accordée par le formateur
# --------------------------------------------------------------------------- #
def _epuiser(client, cours):
    client.post(_url(cours, "start"))
    return client.post(_url(cours, "attempt"), _answers(cours, choice=1), format="json")


def test_formateur_accorde_une_tentative(roles, etudiante, prof, cours):
    client = _client(etudiante)
    _enroll(client, cours["course"])
    grant = f"{API}/courses/{cours['course'].id}/tests/{cours['quiz'].id}/students/{etudiante.id}/extra-attempt"

    # Tentatives pas encore utilisées : rien à accorder.
    resp = _client(prof).post(grant)
    assert resp.status_code == 400 and resp.data["detail"] == "Cet étudiant a encore une tentative à utiliser."

    _epuiser(client, cours)
    row = course_students(cours["course"])[0]["quizzes"][0]
    assert (row["attempts"], row["attempts_allowed"], row["can_grant_attempt"]) == (1, 1, True)

    # Ni l'étudiant ni un autre formateur ne peuvent accorder une tentative.
    assert client.post(grant).status_code == 403
    autre_prof = _user("prof.houessou@acathecpa.test", roles["professor"])
    assert _client(autre_prof).post(grant).status_code == 403

    resp = _client(prof).post(grant)
    assert resp.status_code == 200
    assert resp.data["detail"] == "Une tentative de plus a été accordée à Afi Dossou."
    assert resp.data["attempts_allowed"] == 2
    log = AuditLog.objects.get(action="course.quiz_attempt_granted")
    assert log.actor == prof and log.details["student_id"] == etudiante.id

    # L'étudiant peut repasser le quiz, et le réussir.
    assert client.post(_url(cours, "start")).status_code == 200
    resp = client.post(_url(cours, "attempt"), _answers(cours, choice=0), format="json")
    assert resp.data["test_attempts"][-1]["passed"] is True
    assert course_students(cours["course"])[0]["quizzes"][0]["can_grant_attempt"] is False


def test_admin_accorde_une_tentative(roles, etudiante, cours):
    admin = _user("admin@acathecpa.test", roles["admin"])
    client = _client(etudiante)
    _enroll(client, cours["course"])
    _epuiser(client, cours)
    grant = f"{API}/courses/{cours['course'].id}/tests/{cours['quiz'].id}/students/{etudiante.id}/extra-attempt"
    assert _client(admin).post(grant).status_code == 200


# --------------------------------------------------------------------------- #
# Page Étudiants et chiffres
# --------------------------------------------------------------------------- #
def test_termine_des_100_pourcent_sans_certificat(roles, etudiante, cours):
    Enrollment.objects.create(user=etudiante, course=cours["course"], progress_percentage=100.0)
    row = course_students(cours["course"])[0]
    assert row["is_finished"] is True and row["certificate_code"] is None


def test_etudiants_distincts_du_formateur(roles, etudiante, prof, cours):
    autre = Course.objects.create(title="Homilétique", instructor=prof, status=CourseStatus.PUBLISHED, is_free=True)
    koffi = _user("koffi.mensah@acathecpa.test", roles["student"])
    for course in (cours["course"], autre):
        Enrollment.objects.create(user=etudiante, course=course)
    Enrollment.objects.create(user=koffi, course=autre)

    courses = list(with_instructor_metrics(Course.objects.filter(instructor=prof)))
    assert sum(c.students_count for c in courses) == 3  # inscriptions
    assert {c.instructor_students_count for c in courses} == {2}  # étudiants distincts


def test_points_insuffisants_ecrits_a_la_francaise(roles, etudiante, prof):
    course = Course.objects.create(title="Grec biblique", instructor=prof, status=CourseStatus.PUBLISHED,
                                   is_free=True, points_required_for_certificate=10)
    section = CourseSection.objects.create(course=course, title="Alphabet", order=1)
    quiz = CourseTest.objects.create(section=section, title="Lettres", passing_score=0)
    q = Question.objects.create(test=quiz, question_text="Alpha ?", points=2,
                                options=[{"text": "α", "is_correct": True}, {"text": "β"}])
    client = _client(etudiante)
    _enroll(client, course)
    client.post(f"{API}/courses/{course.id}/tests/{quiz.id}/attempt",
                {"answers": [{"question_id": q.id, "answer": 0}]}, format="json")
    resp = client.post(f"{API}/courses/{course.id}/me/check-certificate")
    assert resp.status_code == 400
    assert resp.data["detail"] == "Il vous manque des points aux quiz pour obtenir le certificat : 2/10."


# --------------------------------------------------------------------------- #
# Quiz chronométré : les questions arrivent avec le démarrage du chronomètre
# --------------------------------------------------------------------------- #
def _lectures(client, c):
    """Toutes les lectures d'un quiz par l'API : (route, quiz renvoyé)."""
    course, section, quiz = c["course"], c["section"], c["quiz"]
    detail = client.get(f"{API}/courses/{course.id}").data
    sections = client.get(f"{API}/courses/{course.id}/sections").data
    out = {
        "cours": detail["sections"][0]["test"],
        "sections du cours": sections[0]["test"],
        "quiz de la section": client.get(f"{API}/courses/sections/{section.id}/tests").data,
        "quiz": client.get(f"{API}/courses/tests/{quiz.id}").data,
    }
    # Le détail d'une section est réservé par permission (formateur, admin).
    one = client.get(f"{API}/courses/sections/{section.id}")
    if one.status_code == 200:
        out["section"] = one.data["test"]
    return out


def _questions_directes(client, c):
    return (
        client.get(f"{API}/courses/tests/{c['quiz'].id}/questions"),
        client.get(f"{API}/courses/questions/{c['choix'].id}"),
    )


def test_questions_du_quiz_chronometre_cachees_avant_le_depart(roles, etudiante, cours):
    client = _client(etudiante)
    _enroll(client, cours["course"])

    for route, quiz in _lectures(client, cours).items():
        assert "questions" not in quiz, route
        assert quiz["question_count"] == 2, route
        assert quiz["questions_locked"] is True, route
        # Les réglages restent visibles : durée, score requis, tentatives.
        assert (quiz["duration_minutes"], quiz["passing_score"], quiz["max_attempts"]) == (10, 50, 1), route
    for resp in _questions_directes(client, cours):
        assert resp.status_code == 403
        assert resp.data["detail"] == "Les questions de ce quiz chronométré s'affichent quand vous le commencez."


def test_questions_donnees_au_depart_et_pendant_la_tentative(roles, etudiante, cours):
    client = _client(etudiante)
    _enroll(client, cours["course"])

    start = client.post(_url(cours, "start"))
    assert start.status_code == 200
    questions = start.data["questions"]
    assert [q["id"] for q in questions] == [cours["choix"].id, cours["ouverte"].id]
    assert questions[0]["options"] == [{"text": "Cinq"}, {"text": "Sept"}]  # jamais les bonnes réponses
    assert "correct_answer_data" not in questions[0]
    assert questions[1]["question_type"] == "essay"

    # Pendant la tentative (rechargement de la page), les lectures habituelles marchent.
    for route, quiz in _lectures(client, cours).items():
        assert [q["id"] for q in quiz["questions"]] == [cours["choix"].id, cours["ouverte"].id], route
        assert all("is_correct" not in o for q in quiz["questions"] for o in q["options"]), route
    assert all(resp.status_code == 200 for resp in _questions_directes(client, cours))
    # La reprise renvoie aussi les questions.
    assert len(client.post(_url(cours, "start"), {"resume": True}, format="json").data["questions"]) == 2

    # Tentative envoyée, plus aucune tentative : la correction est ouverte, les questions aussi.
    assert client.post(_url(cours, "attempt"), _answers(cours), format="json").status_code == 200
    assert "questions" in _lectures(client, cours)["quiz"]


def test_questions_recachees_entre_deux_tentatives(roles, etudiante, cours):
    quiz = cours["quiz"]
    quiz.max_attempts = 2
    quiz.save()
    client = _client(etudiante)
    _enroll(client, cours["course"])
    client.post(_url(cours, "start"))
    client.post(_url(cours, "attempt"), _answers(cours, choice=1), format="json")  # échoué, 1 tentative restante

    assert "questions" not in _lectures(client, cours)["quiz"]
    assert _questions_directes(client, cours)[0].status_code == 403


def test_formateur_voit_toujours_les_questions(roles, etudiante, prof, cours):
    _enroll(_client(etudiante), cours["course"])
    lectures = _lectures(_client(prof), cours)
    assert "section" in lectures
    for route, quiz in lectures.items():
        assert len(quiz["questions"]) == 2, route
        assert "questions_locked" not in quiz, route
    assert all(resp.status_code == 200 for resp in _questions_directes(_client(prof), cours))
    choix = _client(prof).get(f"{API}/courses/tests/{cours['quiz'].id}").data["questions"][0]
    assert choix["options"][0]["is_correct"] is True


def test_quiz_sans_limite_de_temps_lisible_comme_avant(roles, etudiante, cours):
    quiz = cours["quiz"]
    quiz.duration_minutes = None
    quiz.save()
    client = _client(etudiante)
    _enroll(client, cours["course"])
    for route, data in _lectures(client, cours).items():
        assert [q["id"] for q in data["questions"]] == [cours["choix"].id, cours["ouverte"].id], route
        assert "questions_locked" not in data, route
        assert all("is_correct" not in o for q in data["questions"] for o in q["options"]), route
    assert all(resp.status_code == 200 for resp in _questions_directes(client, cours))


# --------------------------------------------------------------------------- #
# Relecture de sécurité (16/12)
# --------------------------------------------------------------------------- #
QUIZ_DEJA_PASSE = (
    "Vous avez déjà passé un quiz de cette formation : la désinscription n'est plus possible. "
    "Contactez l'académie si besoin."
)


def test_desinscription_refusee_apres_un_quiz(roles, etudiante, cours):
    """Échouer, lire la correction, se désinscrire, se réinscrire et renvoyer les
    bonnes réponses : la désinscription est refusée dès qu'un quiz a été passé."""
    client = _client(etudiante)
    course = cours["course"]
    _enroll(client, course)
    progress = client.get(f"{API}/courses/{course.id}/me/progress").data
    assert progress["can_unenroll"] is True

    assert _epuiser(client, cours).data["test_attempts"][-1]["passed"] is False
    correction = client.get(_url(cours, "correction"))
    assert correction.status_code == 200  # tentatives épuisées : les bonnes réponses sont données

    resp = client.post(f"{API}/courses/{course.id}/unenroll")
    assert resp.status_code == 403
    assert resp.data["detail"] == QUIZ_DEJA_PASSE
    assert Enrollment.objects.filter(user=etudiante, course=course).exists()
    assert client.get(f"{API}/courses/{course.id}/me/progress").data["can_unenroll"] is False
    # Les tentatives restent épuisées.
    assert client.post(_url(cours, "start")).status_code == 400


def test_desinscription_refusee_pendant_un_quiz(roles, etudiante, cours):
    client = _client(etudiante)
    _enroll(client, cours["course"])
    client.post(_url(cours, "start"))
    resp = client.post(f"{API}/courses/{cours['course'].id}/unenroll")
    assert resp.status_code == 403 and resp.data["detail"] == QUIZ_DEJA_PASSE


def test_brouillon_en_retard_ne_rouvre_pas_le_quiz(roles, etudiante, cours, monkeypatch):
    """Un brouillon lu avant l'envoi et écrit après ne doit pas rouvrir le quiz
    (preuve de la relecture : il donnait une tentative en plus)."""
    from apps.enrollments import services as enr

    client = _client(etudiante)
    _enroll(client, cours["course"])
    assert client.post(_url(cours, "start")).status_code == 200
    stale = Enrollment.objects.get(user=etudiante, course=cours["course"])  # lu par le brouillon
    first = client.post(_url(cours, "attempt"), _answers(cours, choice=1), format="json")
    assert first.status_code == 200 and len(first.data["test_attempts"]) == 1

    monkeypatch.setattr(enr, "get_enrollment", lambda user_id, course_id: stale)
    assert enr.save_test_draft(etudiante.id, cours["course"].id, cours["quiz"].id, {cours["choix"].id: 0}) == (
        "QuizNotStarted")
    monkeypatch.undo()

    second = client.post(_url(cours, "attempt"), _answers(cours, choice=0), format="json")
    assert second.status_code == 400
    fresh = Enrollment.objects.get(user=etudiante, course=cours["course"])
    assert len(fresh.test_attempts) == 1 and fresh.quizzes_in_progress == {}


def test_lecon_terminee_en_meme_temps_garde_la_tentative(roles, etudiante, cours, monkeypatch):
    """« Leçon terminée » lue avant l'envoi d'un quiz et écrite après : la
    tentative ne doit pas disparaître (preuve de la relecture)."""
    from apps.enrollments import services as enr

    client = _client(etudiante)
    _enroll(client, cours["course"])
    stale = Enrollment.objects.get(user=etudiante, course=cours["course"])  # lu par « leçon terminée »
    assert _epuiser(client, cours).status_code == 200

    monkeypatch.setattr(enr, "get_enrollment", lambda user_id, course_id: stale)
    enr.mark_lesson_completed(etudiante.id, cours["course"].id, cours["lesson"].id)
    monkeypatch.undo()

    fresh = Enrollment.objects.get(user=etudiante, course=cours["course"])
    assert len(fresh.test_attempts) == 1
    assert fresh.completed_lessons == [cours["lesson"].id]


def test_envoi_refuse_quand_toutes_les_tentatives_sont_utilisees_meme_en_cours(roles, etudiante, cours):
    client = _client(etudiante)
    _enroll(client, cours["course"])
    _epuiser(client, cours)
    # État incohérent (ancienne écriture concurrente) : un quiz « en cours » de trop.
    Enrollment.objects.filter(user=etudiante).update(
        quizzes_in_progress={str(cours["quiz"].id): {"started_at": timezone.now().isoformat(), "answers": {}}})
    resp = client.post(_url(cours, "attempt"), _answers(cours, choice=0), format="json")
    assert resp.status_code == 400
    assert resp.data["code"] == "MaxAttemptsReached"
    fresh = Enrollment.objects.get(user=etudiante)
    assert len(fresh.test_attempts) == 1 and fresh.quizzes_in_progress == {}


def test_chaque_ecriture_verrouille_l_inscription(roles, etudiante, prof, cours):
    """Démarrage, brouillon, envoi, leçon, section, progression, tentative
    accordée, certificat et désinscription relisent l'inscription sous verrou
    (SELECT … FOR UPDATE en production)."""
    from django.db.models import QuerySet

    original = QuerySet.select_for_update
    course = cours["course"]
    client = _client(etudiante)
    _enroll(client, course)

    def verrouille(call):
        with mock.patch.object(QuerySet, "select_for_update", autospec=True, side_effect=original) as spy:
            resp = call()
        models = {c.args[0].model for c in spy.call_args_list}
        assert Enrollment in models, resp
        return resp

    verrouille(lambda: client.post(_url(cours, "start")))
    verrouille(lambda: client.put(_url(cours, "draft"), _answers(cours, choice=1), format="json"))
    verrouille(lambda: client.post(_url(cours, "attempt"), _answers(cours, choice=1), format="json"))
    verrouille(lambda: client.post(f"{API}/courses/{course.id}/lessons/{cours['lesson'].id}/complete"))
    verrouille(lambda: client.post(f"{API}/courses/{course.id}/sections/{cours['section'].id}/complete"))
    verrouille(lambda: client.get(f"{API}/courses/{course.id}/me/progress"))
    verrouille(lambda: _client(prof).post(
        f"{API}/courses/{course.id}/tests/{cours['quiz'].id}/students/{etudiante.id}/extra-attempt"))
    verrouille(lambda: client.post(f"{API}/courses/{course.id}/me/check-certificate"))
    autre = Course.objects.create(title="Sans quiz", instructor=prof, status=CourseStatus.PUBLISHED, is_free=True)
    _enroll(client, autre)
    assert verrouille(lambda: client.post(f"{API}/courses/{autre.id}/unenroll")).status_code == 200


def test_inscription_apres_paiement_d_un_cours_depublie(roles, etudiante, prof):
    from apps.enrollments.services import enroll_student_in_course

    from apps.payments.models import Payment, PaymentStatus

    brouillon = Course.objects.create(title="Dépublié", instructor=prof, status=CourseStatus.DRAFT, price=5000)
    Payment.objects.create(user=etudiante, course=brouillon, amount=5000, status=PaymentStatus.COMPLETED)
    assert enroll_student_in_course(brouillon.id, etudiante.id) == "CourseNotPublished"
    enrollment = enroll_student_in_course(brouillon.id, etudiante.id, allow_unpublished=True)
    assert isinstance(enrollment, Enrollment)
    assert enroll_student_in_course(brouillon.id, etudiante.id, allow_unpublished=True) == "AlreadyEnrolled"


def test_migration_0005_tolere_les_donnees_inattendues(roles, etudiante, prof):
    import importlib

    from django.apps import apps as django_apps

    migration = importlib.import_module("apps.enrollments.migrations.0005_activite_et_quiz_en_cours")
    c1 = Course.objects.create(title="A", instructor=prof, status=CourseStatus.PUBLISHED, is_free=True)
    c2 = Course.objects.create(title="B", instructor=prof, status=CourseStatus.PUBLISHED, is_free=True)
    c3 = Course.objects.create(title="C", instructor=prof, status=CourseStatus.PUBLISHED, is_free=True)
    bizarre = Enrollment.objects.create(user=etudiante, course=c1, test_attempts=[
        "texte", None, 3, {"attempted_at": None}, {"attempted_at": "pas une date"}, {"score": 50},
        {"attempted_at": "2026-12-01T10:00:00Z"}, {"attempted_at": "2026-12-02T10:00:00"},
    ])
    objet = Enrollment.objects.create(user=etudiante, course=c2, test_attempts={"attempted_at": "2026-12-03"})
    texte = Enrollment.objects.create(user=etudiante, course=c3, test_attempts="[{\"attempted_at\": \"2030-01-01\"}]")
    Enrollment.objects.update(last_activity_at=None, enrolled_at=timezone.now() - timedelta(days=400))

    migration.remplir_derniere_activite(django_apps, None)

    bizarre.refresh_from_db(); objet.refresh_from_db(); texte.refresh_from_db()
    assert bizarre.last_activity_at.isoformat().startswith("2026-12-02T10:00:00")
    assert objet.last_activity_at == objet.enrolled_at  # rien d'exploitable : la date d'inscription
    assert texte.last_activity_at.year == 2030  # texte JSON relu
