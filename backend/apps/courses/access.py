"""
Who may see what of a course.

Three levels:
    - ``full``    : instructor / admin. Everything, quiz answers included.
    - ``learner`` : enrolled student. Lesson content, but never the answers.
    - ``outline`` : anyone else. Titles, types and durations only.

Views serialize as usual, then pass the data through ``redact_*`` with the
caller's level.

Timed quizzes: a learner sees only the number of questions and the settings
until an attempt is running (the questions come with "start"), so the
questions cannot be prepared before the clock starts. Once the quiz is over
for them (passed or no attempt left), the questions are readable again, with
the correction.
"""
from __future__ import annotations

from typing import Collection, Optional

from rest_framework.exceptions import PermissionDenied

FULL = "full"
LEARNER = "learner"
OUTLINE = "outline"


def _is_admin(user) -> bool:
    role = getattr(user, "role", None)
    return bool(role and role.name in ("admin", "super_admin"))


def can_manage_course(user, course) -> bool:
    if not user or not user.is_authenticated:
        return False
    return bool(user.is_superuser or _is_admin(user) or course.instructor_id == user.id)


def is_enrolled(user, course_id: int) -> bool:
    if not user or not user.is_authenticated:
        return False
    from apps.enrollments.models import Enrollment

    return Enrollment.objects.filter(user_id=user.id, course_id=course_id).exists()


def content_level(user, course) -> str:
    if can_manage_course(user, course):
        return FULL
    if is_enrolled(user, course.id):
        return LEARNER
    return OUTLINE


def assert_can_view_content(user, course) -> str:
    """Return the caller's level, or raise if they may only see the outline."""
    level = content_level(user, course)
    if level == OUTLINE:
        raise PermissionDenied("Inscrivez-vous à ce cours pour accéder à son contenu.")
    return level


# --------------------------------------------------------------------------- #
# Timed quizzes
# --------------------------------------------------------------------------- #
TIMED_QUESTIONS_LOCKED = (
    "Les questions de ce quiz chronométré s'affichent quand vous le commencez."
)


def readable_quizzes(user, course, level: str) -> Collection[int]:
    """Timed quizzes whose questions a learner may read right now (attempt
    running, quiz passed or no attempt left). Empty for other levels: the
    instructor sees everything, the outline never shows questions."""
    if level != LEARNER:
        return frozenset()
    from apps.enrollments import services as enrollment_services

    enrollment = enrollment_services.get_enrollment(user.id, course.id)
    if not enrollment:
        return frozenset()
    return enrollment_services.readable_quiz_ids(enrollment)


def _is_timed(test) -> bool:
    minutes = test.get("duration_minutes") if isinstance(test, dict) else getattr(test, "duration_minutes", None)
    return bool(minutes)


def questions_locked(test, level: str, readable: Collection[int]) -> bool:
    """A learner may not read the questions of a timed quiz before starting it."""
    if level != LEARNER or not _is_timed(test):
        return False
    test_id = test.get("id") if isinstance(test, dict) else getattr(test, "id", None)
    return test_id not in readable


def assert_can_read_questions(user, test_obj, level: str) -> None:
    """Direct reads of the questions (list or one question) of a timed quiz."""
    if level != LEARNER or not _is_timed(test_obj):
        return
    if questions_locked(test_obj, level, readable_quizzes(user, test_obj.section.course, level)):
        raise PermissionDenied(TIMED_QUESTIONS_LOCKED)


# --------------------------------------------------------------------------- #
# Redaction of serialized data
# --------------------------------------------------------------------------- #
def redact_question(data: dict, level: str) -> dict:
    if level == FULL:
        return data
    data = dict(data)
    data.pop("correct_answer_data", None)
    data["options"] = [
        {"text": opt.get("text")} for opt in (data.get("options") or []) if isinstance(opt, dict)
    ]
    return data


def redact_test(data: dict | None, level: str, readable: Optional[Collection[int]] = None) -> dict | None:
    """``readable``: timed quizzes the learner may read (see ``readable_quizzes``);
    by default none, so a timed quiz never shows its questions by mistake."""
    if not data or level == FULL:
        return data
    data = dict(data)
    questions = data.get("questions") or []
    if level == OUTLINE:
        data.pop("questions", None)
        data["question_count"] = len(questions)
    elif questions_locked(data, level, readable or ()):
        data.pop("questions", None)
        data["question_count"] = len(questions)
        data["questions_locked"] = True
    else:
        data["questions"] = [redact_question(q, level) for q in questions]
    return data


def redact_lesson(data: dict, level: str) -> dict:
    if level != OUTLINE:
        return data
    data = dict(data)
    data.pop("content_body", None)
    data.pop("video_url", None)
    return data


def redact_section(data: dict, level: str, readable: Optional[Collection[int]] = None) -> dict:
    if level == FULL:
        return data
    data = dict(data)
    if level == OUTLINE:
        data.pop("text_content", None)
        data.pop("video_url", None)
    if "lessons" in data:
        data["lessons"] = [redact_lesson(l, level) for l in data["lessons"] or []]
    if "test" in data:
        data["test"] = redact_test(data["test"], level, readable)
    return data


def redact_course(data: dict, level: str, readable: Optional[Collection[int]] = None) -> dict:
    if level == FULL:
        return data
    data = dict(data)
    if "sections" in data:
        data["sections"] = [redact_section(s, level, readable) for s in data["sections"] or []]
    return data
