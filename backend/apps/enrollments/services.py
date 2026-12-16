"""
Service layer for enrollment + progression + certificate logic.

Each function returns either a model instance, ``None``, or a sentinel string
(e.g. ``"PaymentRequired"``, ``"NotAllLessonsCompleted"``) that the view layer
maps to the appropriate HTTP error - mirroring the FastAPI behaviour.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Optional, Union

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.courses.models import (
    Course,
    CourseLesson,
    CourseSection,
    CourseStatus,
    CourseTest,
)

from .models import Certificate, Enrollment


# --------------------------------------------------------------------------- #
# Lookups
# --------------------------------------------------------------------------- #
def get_enrollment(user_id: int, course_id: int) -> Optional[Enrollment]:
    return Enrollment.objects.filter(user_id=user_id, course_id=course_id).first()


# Champs de l'inscription modifiés par la progression et les quiz.
STATE_FIELDS = (
    "completed_lessons", "completed_sections", "test_attempts", "test_scores",
    "quizzes_in_progress", "extra_attempts", "progress_percentage",
    "last_activity_at", "completed_at",
)


def _locked_enrollment(user_id: int, course_id: int) -> Optional[Enrollment]:
    """Relit l'inscription et la verrouille jusqu'à la fin de la transaction.

    À appeler DANS ``transaction.atomic()``. Les champs JSON (tentatives, quiz en
    cours, leçons terminées) sont lus puis réécrits : sans verrou, deux requêtes
    simultanées (brouillon et envoi, leçon et quiz) s'écrasaient l'une l'autre.
    """
    return (
        Enrollment.objects.select_for_update()
        .filter(user_id=user_id, course_id=course_id)
        .first()
    )


def _copy_state(source: Enrollment, target: Enrollment) -> None:
    for field in STATE_FIELDS:
        setattr(target, field, getattr(source, field))


def get_user_enrolled_courses(user_id: int, skip: int = 0, limit: int = 100):
    qs = (
        Course.objects.filter(enrollments__user_id=user_id)
        .select_related("instructor")
        .order_by("-enrollments__enrolled_at")
    )
    return list(qs[skip : skip + limit])


def get_certificate_by_id(certificate_id: int) -> Optional[Certificate]:
    return Certificate.objects.filter(pk=certificate_id).select_related("course", "user").first()


def get_certificate_by_code(code: str) -> Optional[Certificate]:
    # Codes are typed by hand (employers, schools): ignore case and spaces.
    code = (code or "").strip()
    if not code:
        return None
    return (
        Certificate.objects.filter(verification_code__iexact=code)
        .select_related("course", "user")
        .first()
    )


def get_certificate_for_course_by_user(
    user_id: int, course_id: int
) -> Optional[Certificate]:
    return Certificate.objects.filter(user_id=user_id, course_id=course_id).first()


def get_certificates_for_user(user_id: int, skip: int = 0, limit: int = 100):
    qs = (
        Certificate.objects.filter(user_id=user_id)
        .select_related("course", "user")
        .order_by("-issue_date")
    )
    return list(qs[skip : skip + limit])


def last_activity(enrollment: Enrollment) -> Optional[datetime]:
    """Dernière activité de l'étudiant sur un cours : leçon terminée, quiz
    commencé ou envoyé, certificat, ou à défaut l'inscription."""
    dates = [d for d in (enrollment.last_activity_at, enrollment.enrolled_at, enrollment.completed_at) if d]
    for attempt in enrollment.test_attempts or []:
        stamp = _parse(attempt.get("attempted_at"))
        if stamp:
            dates.append(stamp)
    return max(dates, default=None)


# --------------------------------------------------------------------------- #
# Enrollment lifecycle
# --------------------------------------------------------------------------- #
def _has_completed_payment(user_id: int, course_id: int) -> bool:
    """
    Stub for the payment gate. The `payments` app hasn't been migrated yet,
    so we lazily import it and degrade gracefully if absent.
    """
    try:
        from apps.payments.services import has_completed_payment  # type: ignore
    except Exception:
        return False
    return bool(has_completed_payment(user_id, course_id))


def is_free_course(course: Course) -> bool:
    return bool(course.is_free) or not course.price or course.price <= 0


def enroll_student_in_course(
    course_id: int, user_id: int, allow_unpublished: bool = False
) -> Union[Enrollment, str]:
    """Inscrit l'étudiant. ``allow_unpublished`` : un paiement réussi pour un
    cours dépublié entre-temps donne quand même accès au cours payé."""
    course = Course.objects.filter(pk=course_id).first()
    if not course:
        return "NotFound"
    if course.status != CourseStatus.PUBLISHED and not allow_unpublished:
        return "CourseNotPublished"

    if get_enrollment(user_id, course_id):
        return "AlreadyEnrolled"

    if not is_free_course(course):
        if not _has_completed_payment(user_id, course_id):
            return "PaymentRequired"

    try:
        with transaction.atomic():
            enrollment = Enrollment.objects.create(
                user_id=user_id, course_id=course_id, last_activity_at=timezone.now()
            )
    except IntegrityError:
        # Deux demandes simultanées : la contrainte (user, course) a gardé la première.
        return "AlreadyEnrolled"
    return enrollment


def unenroll_blocker(enrollment: Enrollment) -> Optional[str]:
    """Pourquoi l'étudiant ne peut pas se désinscrire (None : il le peut).

    - Formation payante : elle a été réglée, l'étudiant passe par l'académie.
    - Un quiz a déjà été passé ou commencé : se désinscrire puis se réinscrire
      remettrait les tentatives à zéro, après avoir vu la correction.
    """
    if not is_free_course(enrollment.course):
        return "PaidCourse"
    if enrollment.test_attempts or enrollment.quizzes_in_progress:
        return "QuizAlreadyTaken"
    return None


def unenroll_student_from_course(course_id: int, user_id: int) -> str:
    """Désinscription par l'étudiant : formations gratuites, sans quiz passé."""
    with transaction.atomic():
        enrollment = _locked_enrollment(user_id, course_id)
        if not enrollment:
            return "NotEnrolled"
        blocker = unenroll_blocker(enrollment)
        if blocker:
            return blocker
        enrollment.delete()
    return "UnenrolledSuccessfully"


# --------------------------------------------------------------------------- #
# Progression
# --------------------------------------------------------------------------- #
def _course_items(course_id: int) -> tuple[set, set]:
    """Leçons et quiz (avec questions) qui comptent dans la progression d'un cours."""
    lesson_ids = set(
        CourseLesson.objects.filter(section__course_id=course_id).values_list("id", flat=True)
    )
    test_ids = set(
        CourseTest.objects.filter(section__course_id=course_id, questions__isnull=False)
        .values_list("id", flat=True)
        .distinct()
    )
    return lesson_ids, test_ids


def _calculate_progress_percentage(
    enrollment: Enrollment, items: Optional[tuple[set, set]] = None
) -> float:
    """Share of the course's lessons done and quizzes passed.

    Seul calcul de la progression : toutes les pages lisent la valeur enregistrée ici.
    Une formation terminée (certificat obtenu) reste à 100 %, même si le cours change.
    """
    if enrollment.completed_at:
        return 100.0
    lesson_ids, test_ids = items or _course_items(enrollment.course_id)
    total = len(lesson_ids) + len(test_ids)
    if total == 0:
        return 0.0
    done = len(lesson_ids & set(enrollment.completed_lessons or [])) + len(
        test_ids & _passed_test_ids(enrollment)
    )
    return round(done / total * 100, 1)


def refresh_course_progress(course_id: Optional[int]) -> int:
    """Recalcule la progression des inscrits quand le contenu du cours change (29c).

    Sans cela, ajouter une leçon laissait l'ancien pourcentage sur le tableau de
    bord (4/8 = 50 %) alors que la fiche du cours affichait 4/9 = 44,4 %.
    Un cours déjà terminé (certificat obtenu) reste à 100 %.
    """
    if not course_id:
        return 0
    items = _course_items(course_id)
    updated = 0
    ids = Enrollment.objects.filter(course_id=course_id, completed_at__isnull=True).values_list("pk", flat=True)
    for pk in list(ids):
        with transaction.atomic():
            enrollment = Enrollment.objects.select_for_update().filter(pk=pk).first()
            if not enrollment or enrollment.completed_at:
                continue
            value = _calculate_progress_percentage(enrollment, items)
            if value != enrollment.progress_percentage:
                enrollment.progress_percentage = value
                enrollment.save(update_fields=["progress_percentage"])
                updated += 1
    return updated


def _passed_test_ids(enrollment: Enrollment) -> set:
    return {
        a.get("test_id") for a in (enrollment.test_attempts or []) if a.get("passed")
    }


def _section_is_complete(section, completed_lesson_ids: set, passed_test_ids: set) -> bool:
    """A section is done when every lesson is done and its quiz (if any) is passed."""
    if not {l.id for l in section.lessons.all()}.issubset(completed_lesson_ids):
        return False
    test = getattr(section, "test", None)
    if test is not None and test.questions.exists() and test.id not in passed_test_ids:
        return False
    return True


def auto_complete_sections(enrollment: Enrollment, course_id: int) -> bool:
    """Mark sections as completed when their lessons are done and quiz passed."""
    course = (
        Course.objects.filter(pk=course_id)
        .prefetch_related("sections__lessons", "sections__test")
        .first()
    )
    if not course:
        return False

    completed_lesson_ids = set(enrollment.completed_lessons or [])
    completed_section_ids = set(enrollment.completed_sections or [])
    passed_test_ids = _passed_test_ids(enrollment)
    changed = False

    for section in course.sections.all():
        if section.id in completed_section_ids:
            continue
        if _section_is_complete(section, completed_lesson_ids, passed_test_ids):
            completed_section_ids.add(section.id)
            changed = True

    if changed:
        enrollment.completed_sections = list(completed_section_ids)
    return changed


def mark_lesson_completed(
    user_id: int, course_id: int, lesson_id: int
) -> Union[Enrollment, str, None]:
    if not CourseLesson.objects.filter(pk=lesson_id, section__course_id=course_id).exists():
        return "LessonNotInCourse" if get_enrollment(user_id, course_id) else None
    with transaction.atomic():
        enrollment = _locked_enrollment(user_id, course_id)
        if not enrollment:
            return None
        if lesson_id in (enrollment.completed_lessons or []):
            return enrollment

        enrollment.completed_lessons = list(enrollment.completed_lessons or []) + [lesson_id]
        enrollment.last_activity_at = timezone.now()
        auto_complete_sections(enrollment, course_id)
        enrollment.progress_percentage = _calculate_progress_percentage(enrollment)
        enrollment.save(update_fields=[
            "completed_lessons", "last_activity_at", "completed_sections", "progress_percentage",
        ])
    return enrollment


def mark_section_completed(
    user_id: int, course_id: int, section_id: int
) -> Union[Enrollment, str, None]:
    """Complete a section only if its lessons are done and its quiz passed."""
    if not get_enrollment(user_id, course_id):
        return None

    section = (
        CourseSection.objects.filter(pk=section_id, course_id=course_id)
        .prefetch_related("lessons")
        .select_related("test")
        .first()
    )
    if not section:
        return "SectionNotInCourse"

    with transaction.atomic():
        enrollment = _locked_enrollment(user_id, course_id)
        if not enrollment:
            return None
        if section_id in (enrollment.completed_sections or []):
            return enrollment
        if not _section_is_complete(
            section, set(enrollment.completed_lessons or []), _passed_test_ids(enrollment)
        ):
            return "SectionNotFinished"
        enrollment.completed_sections = list(enrollment.completed_sections or []) + [section_id]
        enrollment.progress_percentage = _calculate_progress_percentage(enrollment)
        enrollment.save(update_fields=["completed_sections", "progress_percentage"])
    return enrollment


def get_course_test(course_id: int, test_id: int) -> Optional[CourseTest]:
    return (
        CourseTest.objects.filter(pk=test_id, section__course_id=course_id)
        .prefetch_related("questions")
        .first()
    )


# --------------------------------------------------------------------------- #
# Quiz : correction, chronomètre, tentatives
# --------------------------------------------------------------------------- #
# Marge accordée après la fin du temps (réseau lent, envoi automatique).
QUIZ_GRACE_SECONDS = 30
# Longueur maximale d'une réponse libre.
OPEN_ANSWER_MAX_LENGTH = 5000


def _chosen_option(options: list, answer) -> tuple[Optional[int], Optional[dict]]:
    """Resolve an answer (option text or option index) to (index, option dict)."""
    if isinstance(answer, bool) or answer is None:
        return None, None
    if isinstance(answer, int):
        return (answer, options[answer]) if 0 <= answer < len(options) else (None, None)
    for index, opt in enumerate(options):
        if isinstance(opt, dict) and opt.get("text") == answer:
            return index, opt
    return None, None


def _normalize_answers(answers: Optional[dict]) -> dict:
    """Clés en entiers (les brouillons enregistrés en JSON ont des clés texte)."""
    out = {}
    for key, value in (answers or {}).items():
        try:
            out[int(key)] = value
        except (TypeError, ValueError):
            continue
    return out


def is_open_question(question) -> bool:
    """Question sans bonne réponse cochée (réponse libre) : jamais notée."""
    options = [o for o in (question.options or []) if isinstance(o, dict)]
    return not any(o.get("is_correct") for o in options)


def grade_test(test: CourseTest, answers: dict) -> dict:
    """
    Grade a submission on the server.

    ``answers`` maps question id -> chosen option (text or index), or the text
    written for an open question. Open questions are not graded: they are kept
    with the attempt for the instructor. A quiz made only of open questions is
    passed as soon as it is sent.
    """
    answers = _normalize_answers(answers)
    earned = 0.0
    possible = 0.0
    summary = []
    open_answers = []
    for q in test.questions.all():
        options = [o for o in (q.options or []) if isinstance(o, dict)]
        if is_open_question(q):
            text = answers.get(q.id)
            if isinstance(text, str) and text.strip():
                open_answers.append(
                    {"question_id": q.id, "answer": text.strip()[:OPEN_ANSWER_MAX_LENGTH]}
                )
            continue
        points = q.points or 0
        possible += points
        index, chosen = _chosen_option(options, answers.get(q.id))
        correct = bool(chosen and chosen.get("is_correct"))
        if correct:
            earned += points
        summary.append({
            "question_id": q.id,
            "is_correct": correct,
            "points_earned": points if correct else 0,
            # Gardée pour afficher « (votre réponse) » dans la correction.
            "chosen_option": index,
        })

    score = round(earned / possible * 100, 2) if possible else 100.0
    passing = test.passing_score if test.passing_score is not None else 70
    return {
        "score": score,
        "passed": score >= passing,
        "points_earned": earned,
        "points_possible": possible,
        "questions_summary": summary,
        "open_answers": open_answers,
    }


def count_attempts(enrollment: Enrollment, test_id: int) -> int:
    return sum(1 for a in (enrollment.test_attempts or []) if a.get("test_id") == test_id)


def extra_attempts_for(enrollment: Enrollment, test_id: int) -> int:
    try:
        return int((enrollment.extra_attempts or {}).get(str(test_id), 0))
    except (TypeError, ValueError):
        return 0


def allowed_attempts(enrollment: Enrollment, test: CourseTest) -> Optional[int]:
    """Tentatives permises (None : sans limite), tentatives accordées comprises."""
    if not test.max_attempts:
        return None
    return test.max_attempts + extra_attempts_for(enrollment, test.id)


def _pending(enrollment: Enrollment, test_id: int) -> Optional[dict]:
    entry = (enrollment.quizzes_in_progress or {}).get(str(test_id))
    return entry if isinstance(entry, dict) and entry.get("started_at") else None


def _parse(stamp: Optional[str]) -> Optional[datetime]:
    try:
        value = datetime.fromisoformat(stamp or "")
    except (TypeError, ValueError):
        return None
    return value if timezone.is_aware(value) else timezone.make_aware(value)


def quiz_deadline(test: CourseTest, started_at: Optional[datetime]) -> Optional[datetime]:
    """Fin du temps d'un quiz minuté (None : pas de limite de temps)."""
    if not started_at or not test.duration_minutes or test.duration_minutes <= 0:
        return None
    return started_at + timedelta(minutes=test.duration_minutes)


def _is_late(test: CourseTest, pending: dict, now: datetime) -> bool:
    deadline = quiz_deadline(test, _parse(pending.get("started_at")))
    return bool(deadline) and now > deadline + timedelta(seconds=QUIZ_GRACE_SECONDS)


def _store_attempt(
    enrollment: Enrollment,
    test: CourseTest,
    answers: dict,
    attempted_at: datetime,
    *,
    started_at: Optional[datetime] = None,
    timed_out: bool = False,
) -> dict:
    """Corrige et ajoute une tentative à l'inscription (sans enregistrer en base)."""
    result = grade_test(test, answers)
    attempt = {
        "test_id": test.id,
        "attempt_number": count_attempts(enrollment, test.id) + 1,
        "score": result["score"],
        "passed": result["passed"],
        "points_earned": result["points_earned"],
        "points_possible": result["points_possible"],
        "attempted_at": attempted_at.isoformat(),
        "questions_summary": result["questions_summary"],
        "open_answers": result["open_answers"],
    }
    if started_at:
        attempt["started_at"] = started_at.isoformat()
    if timed_out:
        # Temps écoulé : seules les réponses reçues à temps ont été comptées.
        attempt["timed_out"] = True
    enrollment.test_attempts = list(enrollment.test_attempts or []) + [attempt]

    # Keep the best result per test
    scores = list(enrollment.test_scores or [])
    entry = {"test_id": test.id, "score": result["score"], "points": result["points_earned"]}
    for i, s in enumerate(scores):
        if s.get("test_id") == test.id:
            if result["score"] >= s.get("score", 0):
                scores[i] = entry
            break
    else:
        scores.append(entry)
    enrollment.test_scores = scores

    in_progress = dict(enrollment.quizzes_in_progress or {})
    in_progress.pop(str(test.id), None)
    enrollment.quizzes_in_progress = in_progress
    enrollment.last_activity_at = max(
        [d for d in (enrollment.last_activity_at, attempted_at) if d]
    )
    return attempt


def _finish_progress(enrollment: Enrollment) -> None:
    """Enregistre une tentative (inscription verrouillée par l'appelant)."""
    auto_complete_sections(enrollment, enrollment.course_id)
    enrollment.progress_percentage = _calculate_progress_percentage(enrollment)
    enrollment.save(update_fields=[
        "test_attempts", "test_scores", "quizzes_in_progress", "last_activity_at",
        "completed_sections", "progress_percentage",
    ])


def close_expired_quizzes(enrollment: Enrollment, now: Optional[datetime] = None) -> bool:
    """Quiz minutés commencés puis abandonnés : une fois le temps (et la marge)
    passé, la tentative compte avec les réponses enregistrées à temps (ou zéro).

    Pour les lectures : l'inscription est relue et verrouillée, puis l'objet
    reçu est mis à jour.
    """
    if not enrollment.quizzes_in_progress:
        return False
    with transaction.atomic():
        locked = Enrollment.objects.select_for_update().filter(pk=enrollment.pk).first()
        if locked is None:
            return False
        changed = _close_expired_locked(locked, now)
    _copy_state(locked, enrollment)
    return changed


def _close_expired_locked(enrollment: Enrollment, now: Optional[datetime] = None) -> bool:
    """Même chose, sur une inscription déjà verrouillée par l'appelant."""
    pending = enrollment.quizzes_in_progress or {}
    if not pending:
        return False
    now = now or timezone.now()
    tests = {
        t.id: t
        for t in CourseTest.objects.filter(
            pk__in=[int(k) for k in pending if str(k).isdigit()],
            section__course_id=enrollment.course_id,
        ).prefetch_related("questions")
    }
    changed = False
    for key, entry in list(pending.items()):
        test = tests.get(int(key)) if str(key).isdigit() else None
        if test is None:
            # Quiz supprimé entre-temps : rien à compter.
            rest = dict(enrollment.quizzes_in_progress or {})
            rest.pop(key, None)
            enrollment.quizzes_in_progress = rest
            changed = True
            continue
        if not isinstance(entry, dict) or not _is_late(test, entry, now):
            continue
        started_at = _parse(entry.get("started_at"))
        _store_attempt(
            enrollment, test, entry.get("answers") or {},
            quiz_deadline(test, started_at) or now,
            started_at=started_at, timed_out=True,
        )
        changed = True
    if changed:
        _finish_progress(enrollment)
    return changed


def refresh_progress(user_id: int, course_id: int) -> Optional[Enrollment]:
    """Progression telle que l'étudiant la lit : quiz abandonnés fermés,
    sections et pourcentage recalculés, le tout sous verrou."""
    with transaction.atomic():
        enrollment = _locked_enrollment(user_id, course_id)
        if not enrollment:
            return None
        _close_expired_locked(enrollment)
        auto_complete_sections(enrollment, course_id)
        enrollment.progress_percentage = _calculate_progress_percentage(enrollment)
        enrollment.save(update_fields=["completed_sections", "progress_percentage"])
    return enrollment


def readable_quiz_ids(enrollment: Enrollment) -> set:
    """Quiz dont l'étudiant peut lire les questions même s'ils sont chronométrés :
    tentative en cours, quiz réussi, ou plus aucune tentative (la correction est
    alors ouverte). Avant de commencer, il ne voit que le nombre de questions :
    les questions arrivent avec le démarrage du chronomètre.
    """
    close_expired_quizzes(enrollment)
    readable = {int(k) for k in (enrollment.quizzes_in_progress or {}) if str(k).isdigit()}
    readable |= {t for t in _passed_test_ids(enrollment) if isinstance(t, int)}
    attempted = {a.get("test_id") for a in (enrollment.test_attempts or []) if isinstance(a.get("test_id"), int)}
    if attempted - readable:
        for test in CourseTest.objects.filter(
            pk__in=attempted - readable, section__course_id=enrollment.course_id, max_attempts__isnull=False,
        ):
            allowed = allowed_attempts(enrollment, test)
            if allowed is not None and count_attempts(enrollment, test.id) >= allowed:
                readable.add(test.id)
    return readable


def quiz_questions(test: CourseTest) -> list:
    """Questions envoyées au démarrage du quiz : texte, type, points et options,
    jamais les bonnes réponses."""
    questions = []
    for q in test.questions.all():
        questions.append({
            "id": q.id,
            "test_id": test.id,
            "question_text": q.question_text,
            "question_type": q.question_type,
            "points": q.points,
            "options": [{"text": o.get("text")} for o in (q.options or []) if isinstance(o, dict)],
        })
    return questions


def quiz_state(enrollment: Enrollment, test: CourseTest, now: Optional[datetime] = None) -> dict:
    """Où en est l'étudiant sur un quiz : tentative en cours, temps restant, tentatives."""
    now = now or timezone.now()
    pending = _pending(enrollment, test.id)
    started_at = _parse(pending.get("started_at")) if pending else None
    deadline = quiz_deadline(test, started_at)
    remaining = None
    if deadline:
        remaining = max(0, int((deadline - now).total_seconds()))
    used = count_attempts(enrollment, test.id)
    allowed = allowed_attempts(enrollment, test)
    return {
        "test_id": test.id,
        "in_progress": bool(pending),
        "started_at": started_at.isoformat() if started_at else None,
        "deadline": deadline.isoformat() if deadline else None,
        "remaining_seconds": remaining,
        "answers": (pending or {}).get("answers") or {},
        "attempts_used": used,
        "attempts_allowed": allowed,
        "extra_attempts": extra_attempts_for(enrollment, test.id),
    }


def _load_quiz(user_id: int, course_id: int, test_id: int):
    """Inscription verrouillée (appel dans transaction.atomic) et quiz du cours."""
    enrollment = _locked_enrollment(user_id, course_id)
    if not enrollment:
        return "NotEnrolled", None
    test = get_course_test(course_id, test_id)
    if not test:
        return "TestNotInCourse", None
    return enrollment, test


def start_test(
    user_id: int, course_id: int, test_id: int, resume_only: bool = False
) -> Union[dict, str]:
    """L'étudiant commence (ou reprend) un quiz : l'heure de départ est gardée
    par l'API, un rechargement de la page reprend le même compte à rebours.
    Une tentative commencée compte.

    ``resume_only`` : reprendre seulement la tentative en cours, sans en
    commencer une nouvelle si son temps est écoulé entre-temps.
    """
    with transaction.atomic():
        enrollment, test = _load_quiz(user_id, course_id, test_id)
        if test is None:
            return enrollment
        now = timezone.now()
        _close_expired_locked(enrollment, now)
        if _pending(enrollment, test.id):
            return quiz_state(enrollment, test, now)
        if resume_only:
            return "NothingToResume"

        allowed = allowed_attempts(enrollment, test)
        if allowed is not None and count_attempts(enrollment, test.id) >= allowed:
            return "MaxAttemptsReached"

        in_progress = dict(enrollment.quizzes_in_progress or {})
        in_progress[str(test.id)] = {"started_at": now.isoformat(), "answers": {}, "saved_at": None}
        enrollment.quizzes_in_progress = in_progress
        enrollment.last_activity_at = now
        enrollment.save(update_fields=["quizzes_in_progress", "last_activity_at"])
        return quiz_state(enrollment, test, now)


def _clean_draft(test: CourseTest, answers: dict) -> dict:
    """Garde seulement les réponses aux questions du quiz (texte libre raccourci)."""
    question_ids = {q.id for q in test.questions.all()}
    out = {}
    for qid, value in _normalize_answers(answers).items():
        if qid not in question_ids or value is None or isinstance(value, bool):
            continue
        if isinstance(value, str):
            value = value[:OPEN_ANSWER_MAX_LENGTH]
        elif not isinstance(value, int):
            continue
        out[str(qid)] = value
    return out


def save_test_draft(user_id: int, course_id: int, test_id: int, answers: dict) -> Union[dict, str]:
    """Réponses enregistrées au fil du quiz : ce sont elles qui comptent si le
    temps est écoulé avant l'envoi (page fermée, connexion perdue).

    Sous verrou : un brouillon reçu après l'envoi trouve le quiz fermé et ne
    le rouvre jamais.
    """
    with transaction.atomic():
        enrollment, test = _load_quiz(user_id, course_id, test_id)
        if test is None:
            return enrollment
        now = timezone.now()
        pending = _pending(enrollment, test.id)
        if not pending:
            return "QuizNotStarted"
        if _is_late(test, pending, now):
            _close_expired_locked(enrollment, now)
            return "TimeUp"
        in_progress = dict(enrollment.quizzes_in_progress or {})
        in_progress[str(test.id)] = {
            **pending, "answers": _clean_draft(test, answers), "saved_at": now.isoformat(),
        }
        enrollment.quizzes_in_progress = in_progress
        enrollment.save(update_fields=["quizzes_in_progress"])
        return quiz_state(enrollment, test, now)


def get_test_correction(user_id: int, course_id: int, test_id: int) -> Union[dict, str]:
    """
    Les bonnes réponses d'un quiz, données seulement une fois le quiz réussi ou
    toutes les tentatives utilisées (sinon elles serviraient à tricher).
    """
    enrollment = get_enrollment(user_id, course_id)
    if not enrollment:
        return "NotEnrolled"
    test = get_course_test(course_id, test_id)
    if not test:
        return "TestNotInCourse"
    attempts = [a for a in (enrollment.test_attempts or []) if a.get("test_id") == test_id]
    passed = any(a.get("passed") for a in attempts)
    allowed = allowed_attempts(enrollment, test)
    exhausted = allowed is not None and len(attempts) >= allowed and not _pending(enrollment, test_id)
    if not (passed or exhausted):
        return "CorrectionLocked"
    questions = []
    for q in test.questions.all():
        options = [o for o in (q.options or []) if isinstance(o, dict)]
        questions.append({
            "question_id": q.id,
            "correct_options": [i for i, o in enumerate(options) if o.get("is_correct")],
        })
    return {"test_id": test_id, "questions": questions}


def record_test_attempt(
    user_id: int,
    course_id: int,
    test_id: int,
    answers: dict,
    attempted_at: Optional[datetime] = None,
) -> Union[Enrollment, str]:
    """Envoi des réponses d'un quiz.

    - Quiz commencé (start_test) : les réponses comptent si elles arrivent avant
      la fin du temps + 30 s ; après, la tentative compte avec les réponses
      enregistrées à temps (ou zéro).
    - Quiz minuté jamais commencé : refusé (le chronomètre est tenu par l'API).
    - Quiz sans limite de temps : peut être envoyé directement.
    - Dans tous les cas, jamais plus de tentatives que permis (même si un quiz
      est noté « en cours »).
    """
    with transaction.atomic():
        enrollment, test = _load_quiz(user_id, course_id, test_id)
        if test is None:
            return enrollment

        now = attempted_at or timezone.now()
        allowed = allowed_attempts(enrollment, test)
        exhausted = allowed is not None and count_attempts(enrollment, test.id) >= allowed
        pending = _pending(enrollment, test.id)
        if pending:
            if exhausted:
                # Quiz noté « en cours » alors que tout est utilisé : on le ferme sans compter.
                in_progress = dict(enrollment.quizzes_in_progress or {})
                in_progress.pop(str(test.id), None)
                enrollment.quizzes_in_progress = in_progress
                enrollment.save(update_fields=["quizzes_in_progress"])
                return "MaxAttemptsReached"
            started_at = _parse(pending.get("started_at"))
            if _is_late(test, pending, now):
                _store_attempt(
                    enrollment, test, pending.get("answers") or {},
                    quiz_deadline(test, started_at) or now,
                    started_at=started_at, timed_out=True,
                )
            else:
                _store_attempt(enrollment, test, answers, now, started_at=started_at)
            _finish_progress(enrollment)
            return enrollment

        if quiz_deadline(test, now):
            last = next(
                (a for a in reversed(enrollment.test_attempts or []) if a.get("test_id") == test.id), None
            )
            if last and last.get("timed_out"):
                return "TimeUp"
            if exhausted:
                return "MaxAttemptsReached"
            return "QuizNotStarted"

        if exhausted:
            return "MaxAttemptsReached"

        _store_attempt(enrollment, test, answers, now)
        _finish_progress(enrollment)
        return enrollment


def can_grant_attempt(enrollment: Enrollment, test: CourseTest) -> bool:
    """Une tentative en plus n'a de sens que si toutes sont utilisées sans réussite."""
    allowed = allowed_attempts(enrollment, test)
    if allowed is None:
        return False
    attempts = [a for a in (enrollment.test_attempts or []) if a.get("test_id") == test.id]
    return (
        len(attempts) >= allowed
        and not any(a.get("passed") for a in attempts)
        and not _pending(enrollment, test.id)
    )


def grant_extra_attempt(course_id: int, test_id: int, student_id: int) -> Union[Enrollment, str]:
    """Le formateur (ou un admin) accorde une tentative de plus à un étudiant."""
    with transaction.atomic():
        enrollment, test = _load_quiz(student_id, course_id, test_id)
        if test is None:
            return enrollment
        _close_expired_locked(enrollment)
        if not test.max_attempts:
            return "Unlimited"
        attempts = [a for a in (enrollment.test_attempts or []) if a.get("test_id") == test.id]
        if any(a.get("passed") for a in attempts):
            return "AlreadyPassed"
        if not can_grant_attempt(enrollment, test):
            return "AttemptsLeft"
        extra = dict(enrollment.extra_attempts or {})
        extra[str(test.id)] = extra_attempts_for(enrollment, test.id) + 1
        enrollment.extra_attempts = extra
        enrollment.save(update_fields=["extra_attempts"])
        return enrollment


# --------------------------------------------------------------------------- #
# Certificate logic
# --------------------------------------------------------------------------- #
def _gen_verification_code() -> str:
    return f"CERT-{uuid.uuid4().hex[:10].upper()}"


def create_certificate(
    user_id: int,
    course_id: int,
    issue_date: Optional[datetime] = None,
) -> Optional[Certificate]:
    existing = get_certificate_for_course_by_user(user_id, course_id)
    if existing:
        return existing

    code = _gen_verification_code()
    return Certificate.objects.create(
        user_id=user_id,
        course_id=course_id,
        issue_date=issue_date or timezone.now(),
        verification_code=code,
        certificate_url=f"/certificates/verify/{code}",
    )


@transaction.atomic
def check_and_issue_certificate(
    user_id: int, course_id: int
) -> Union[Certificate, str]:
    enrollment = _locked_enrollment(user_id, course_id)
    if not enrollment:
        return "EnrollmentNotFound"

    course = (
        Course.objects.filter(pk=course_id)
        .prefetch_related("sections__lessons", "sections__test")
        .first()
    )
    if not course:
        return "CourseNotFound"

    if get_certificate_for_course_by_user(user_id, course_id):
        return "CertificateAlreadyIssued"

    from apps.courses.services import has_learning_content

    # Nothing to complete means nothing to certify.
    if not has_learning_content(course_id):
        return "CourseEmpty"

    # All lessons completed?
    all_lesson_ids = {l.id for s in course.sections.all() for l in s.lessons.all()}
    completed_lessons = set(enrollment.completed_lessons or [])
    if not all_lesson_ids.issubset(completed_lessons):
        return "NotAllLessonsCompleted"

    # Auto-complete sections then verify
    auto_complete_sections(enrollment, course_id)
    enrollment.save(update_fields=["completed_sections"])

    all_section_ids = {s.id for s in course.sections.all()}
    if not all_section_ids.issubset(set(enrollment.completed_sections or [])):
        return "NotAllSectionsCompleted"

    # Points required ?
    required_points = course.points_required_for_certificate
    if required_points and required_points > 0:
        total_points = sum(s.get("points", 0) or 0 for s in (enrollment.test_scores or []))
        if total_points < required_points:
            return f"PointsNotMet:{total_points}/{required_points}"

    cert = create_certificate(user_id=user_id, course_id=course_id)
    if not cert:
        return "CertificateCreationError"

    enrollment.completed_at = timezone.now()
    enrollment.last_activity_at = enrollment.completed_at
    enrollment.progress_percentage = 100.0
    enrollment.save(update_fields=["completed_at", "last_activity_at", "progress_percentage"])
    return cert


def format_points(value) -> str:
    """Nombre de points à la française : 2.0 -> « 2 », 2.5 -> « 2,5 »."""
    number = round(float(value or 0), 2)
    if number == int(number):
        return str(int(number))
    return f"{number:.2f}".rstrip("0").replace(".", ",")
