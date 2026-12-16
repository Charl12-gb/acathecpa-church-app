"""
Rédaction par Claude : validation des demandes, appel (ou simulation) et
contrôle des réponses.

Une réponse inutilisable (format faux, mauvais nombre de leçons, aucune
question valable…) est un échec : AIFailed, et les crédits sont rendus.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from . import claude, prompts, simulation
from .cleaning import clean_html, clean_list, clean_text, html_has_text, html_to_text
from .models import AIAction

LANGUAGES = ("fr", "en")
LEVELS = ("beginner", "intermediate", "advanced")
TONES = ("pedagogique", "inspirant", "formel", "convivial")
LENGTHS = ("court", "moyen", "long")
QUESTION_TYPES = ("multiple_choice", "essay")
FIELD_FORMATS = ("text", "html", "list")
CONTEXT_KINDS = ("course", "article")

QUIZ_LESSONS_MAX_CHARS = 30_000
SECTION_MAX_CHARS = 60_000
FIELD_MAX_CHARS = 60_000
ARTICLE_DESCRIPTION_MAX = 300  # comme apps/content/serializers.py


class InputErrors(Exception):
    def __init__(self, errors: dict[str, list[str]]):
        super().__init__("invalid input")
        self.errors = errors


# --------------------------------------------------------------------------- #
# Validation des entrées
# --------------------------------------------------------------------------- #
class _Reader:
    """Lit ``input`` champ par champ et note les erreurs (clés « input.<champ> »)."""

    def __init__(self, data: Any, prefix: str = "input"):
        self.data = data if isinstance(data, dict) else {}
        self.prefix = prefix
        self.errors: dict[str, list[str]] = {}

    def error(self, key: str, message: str) -> None:
        self.errors.setdefault(f"{self.prefix}.{key}", []).append(message)

    def text(self, key: str, max_length: int, *, required: str | None = None,
             too_long: str | None = None, source: dict | None = None, path: str | None = None) -> str:
        source = self.data if source is None else source
        path = path or key
        value = source.get(key) if isinstance(source, dict) else None
        if value is None:
            value = ""
        if not isinstance(value, str):
            self.error(path, "Ce champ doit être un texte.")
            return ""
        value = value.strip()
        if required and not value:
            self.error(path, required)
        elif len(value) > max_length:
            self.error(path, too_long or f"Ce texte ne doit pas dépasser {max_length:,} caractères.".replace(",", " "))
        return value

    def integer(self, key: str, minimum: int, maximum: int, default: int, message: str) -> int:
        value = self.data.get(key)
        if value is None or value == "":
            return default
        if isinstance(value, bool):
            self.error(key, message)
            return default
        try:
            number = int(str(value).strip())
        except ValueError:
            self.error(key, message)
            return default
        if not minimum <= number <= maximum:
            self.error(key, message)
            return default
        return number

    def choice(self, key: str, choices: tuple, default: str, message: str, *, allow_empty: bool = False) -> str:
        value = self.data.get(key)
        if value is None or value == "":
            return default
        if value not in choices:
            self.error(key, message)
            return default
        return value

    def str_list(self, key: str, max_items: int, max_length: int, message: str, *, source: dict | None = None,
                 path: str | None = None) -> list[str]:
        source = self.data if source is None else source
        path = path or key
        value = source.get(key) if isinstance(source, dict) else None
        if value is None:
            return []
        if not isinstance(value, list) or len(value) > max_items:
            self.error(path, message)
            return []
        items = []
        for item in value:
            if not isinstance(item, str) or len(item.strip()) > max_length:
                self.error(path, message)
                return []
            if item.strip():
                items.append(item.strip())
        return items

    def language(self) -> str:
        return self.choice("language", LANGUAGES, "fr", "Langue inconnue : choisissez le français ou l'anglais.")

    def finish(self) -> None:
        if self.errors:
            raise InputErrors(self.errors)


def _course_plan_input(r: _Reader) -> dict:
    data = {
        "topic": r.text("topic", 500, required="Indiquez le sujet du cours.",
                        too_long="Le sujet ne doit pas dépasser 500 caractères."),
        "audience": r.text("audience", 300, too_long="Le public visé ne doit pas dépasser 300 caractères."),
        "level": r.choice("level", LEVELS, "", "Niveau inconnu : débutant, intermédiaire ou avancé."),
        "sections_count": r.integer("sections_count", 1, 12, 4, "Le nombre de sections doit être compris entre 1 et 12."),
        "lessons_per_section": r.integer("lessons_per_section", 1, 8, 3,
                                         "Le nombre de leçons par section doit être compris entre 1 et 8."),
        "categories": r.str_list("categories", 100, 128, "Liste de catégories invalide."),
        "notes": r.text("notes", 4000, too_long="Les précisions ne doivent pas dépasser 4 000 caractères."),
        "language": r.language(),
    }
    return data


def _course_lesson_input(r: _Reader) -> dict:
    course = r.data.get("course") if isinstance(r.data.get("course"), dict) else {}
    course_data = {
        "title": r.text("title", 255, required="Indiquez le titre du cours.", source=course, path="course.title",
                        too_long="Le titre du cours ne doit pas dépasser 255 caractères."),
        "description": r.text("description", 5000, source=course, path="course.description",
                              too_long="La description du cours ne doit pas dépasser 5 000 caractères."),
        "level": course.get("level") if course.get("level") in LEVELS else "",
    }
    return {
        "course": {k: v for k, v in course_data.items() if v},
        "section_title": r.text("section_title", 255, too_long="Le titre de la section ne doit pas dépasser 255 caractères."),
        "lesson_title": r.text("lesson_title", 255, required="Indiquez le titre de la leçon.",
                               too_long="Le titre de la leçon ne doit pas dépasser 255 caractères."),
        "other_lessons": r.str_list("other_lessons", 60, 255, "Liste des autres leçons invalide (60 au plus)."),
        "notes": r.text("notes", 4000, too_long="Les précisions ne doivent pas dépasser 4 000 caractères."),
        "language": r.language(),
    }


def _course_quiz_input(r: _Reader) -> dict:
    lessons_raw = r.data.get("lessons")
    lessons = []
    if lessons_raw is not None and (not isinstance(lessons_raw, list) or len(lessons_raw) > 100):
        r.error("lessons", "Liste des leçons invalide.")
        lessons_raw = []
    total = 0
    for item in lessons_raw or []:
        if not isinstance(item, dict) or not isinstance(item.get("title", ""), str) \
                or not isinstance(item.get("content", ""), str):
            r.error("lessons", "Liste des leçons invalide.")
            break
        title = clean_text(item.get("title") or "", 255)
        content = html_to_text(item.get("content") or "")
        total += len(content)
        if title or content:
            lessons.append({"title": title, "content": content})
    if total > QUIZ_LESSONS_MAX_CHARS:
        r.error("lessons", "Les leçons choisies sont trop longues (30 000 caractères au plus) : "
                           "choisissez moins de leçons.")
    types = r.data.get("question_types")
    if types is None or types == []:
        types = ["multiple_choice"]
    if not isinstance(types, list) or any(t not in QUESTION_TYPES for t in types):
        r.error("question_types", "Types de questions inconnus : choix multiple ou réponse libre.")
        types = ["multiple_choice"]
    types = [t for t in QUESTION_TYPES if t in types]
    return {
        "course_title": r.text("course_title", 255, required="Indiquez le titre du cours.",
                               too_long="Le titre du cours ne doit pas dépasser 255 caractères."),
        "scope_title": r.text("scope_title", 255, too_long="Le titre ne doit pas dépasser 255 caractères."),
        "lessons": lessons,
        "questions_count": r.integer("questions_count", 1, 20, 5,
                                     "Le nombre de questions doit être compris entre 1 et 20."),
        "question_types": types,
        "language": r.language(),
    }


def _section_edit_input(r: _Reader) -> dict:
    course = r.data.get("course") if isinstance(r.data.get("course"), dict) else {}
    section = r.data.get("section")
    if not isinstance(section, dict):
        r.error("section", "Indiquez la section à modifier.")
        section = {}
    course_data = {
        "title": r.text("title", 255, required="Indiquez le titre du cours.", source=course, path="course.title",
                        too_long="Le titre du cours ne doit pas dépasser 255 caractères."),
        "description": r.text("description", 5000, source=course, path="course.description",
                              too_long="La description du cours ne doit pas dépasser 5 000 caractères."),
    }
    lessons_raw = section.get("lessons") or []
    lessons = []
    if not isinstance(lessons_raw, list) or len(lessons_raw) > 60:
        r.error("section.lessons", "Liste des leçons invalide (60 au plus).")
        lessons_raw = []
    for index, item in enumerate(lessons_raw):
        if not isinstance(item, dict):
            r.error("section.lessons", "Liste des leçons invalide.")
            break
        lessons.append({
            "title": r.text("title", 255, source=item, path=f"section.lessons.{index}.title",
                            too_long="Le titre d'une leçon ne doit pas dépasser 255 caractères."),
            "content_body": r.text("content_body", SECTION_MAX_CHARS, source=item,
                                   path=f"section.lessons.{index}.content_body"),
        })
    section_data = {
        "title": r.text("title", 255, source=section, path="section.title",
                        too_long="Le titre de la section ne doit pas dépasser 255 caractères."),
        "text_content": r.text("text_content", SECTION_MAX_CHARS, source=section, path="section.text_content"),
        "lessons": lessons,
    }
    instruction = r.text("instruction", 2000, required="Indiquez ce qu'il faut modifier.",
                         too_long="La consigne ne doit pas dépasser 2 000 caractères.")
    size = (
        len(section_data["title"]) + len(section_data["text_content"])
        + sum(len(l["title"]) + len(l["content_body"]) for l in lessons)
        + len(course_data["title"]) + len(course_data["description"]) + len(instruction)
    )
    if size > SECTION_MAX_CHARS:
        r.error("section", "Cette section est trop longue pour être modifiée en une fois "
                           "(60 000 caractères au plus) : modifiez plutôt ses leçons une à une.")
    return {
        "course": {k: v for k, v in course_data.items() if v},
        "section": section_data,
        "instruction": instruction,
        "language": r.language(),
    }


def _article_input(r: _Reader) -> dict:
    return {
        "topic": r.text("topic", 500, required="Indiquez le sujet de l'article.",
                        too_long="Le sujet ne doit pas dépasser 500 caractères."),
        "audience": r.text("audience", 300, too_long="Le public visé ne doit pas dépasser 300 caractères."),
        "tone": r.choice("tone", TONES, "pedagogique", "Ton inconnu : pédagogique, inspirant, formel ou convivial."),
        "length": r.choice("length", LENGTHS, "moyen", "Longueur inconnue : court, moyen ou long."),
        "notes": r.text("notes", 4000, too_long="Les précisions ne doivent pas dépasser 4 000 caractères."),
        "language": r.language(),
    }


def _field_edit_input(r: _Reader) -> dict:
    field = r.data.get("field")
    if not isinstance(field, dict):
        r.error("field", "Indiquez le champ à modifier.")
        field = {}
    fmt = field.get("format") or "text"
    if fmt not in FIELD_FORMATS:
        r.error("field.format", "Format de champ inconnu : texte, texte mis en forme ou liste.")
        fmt = "text"
    raw_value = field.get("value")
    if raw_value is None:
        raw_value = [] if fmt == "list" else ""
    if fmt == "list":
        if not isinstance(raw_value, list) or any(not isinstance(v, str) for v in raw_value):
            r.error("field.value", "La valeur doit être une liste de textes.")
            raw_value = []
        value: Any = [v.strip() for v in raw_value if v.strip()]
        size = sum(len(v) for v in value)
    else:
        if not isinstance(raw_value, str):
            r.error("field.value", "La valeur doit être un texte.")
            raw_value = ""
        value = raw_value
        size = len(value)
    if size > FIELD_MAX_CHARS:
        r.error("field.value", "Ce champ est trop long pour être modifié en une fois (60 000 caractères au plus).")
    context = r.data.get("context") if isinstance(r.data.get("context"), dict) else {}
    kind = context.get("kind") or "course"
    if kind not in CONTEXT_KINDS:
        r.error("context.kind", "Contexte inconnu : cours ou article.")
        kind = "course"
    return {
        "field": {
            "label": r.text("label", 100, required="Indiquez le nom du champ.", source=field, path="field.label",
                            too_long="Le nom du champ ne doit pas dépasser 100 caractères."),
            "format": fmt,
            "value": value,
        },
        "instruction": r.text("instruction", 2000, required="Indiquez ce qu'il faut modifier.",
                              too_long="La consigne ne doit pas dépasser 2 000 caractères."),
        "context": {
            "kind": kind,
            **{k: v for k, v in {
                "title": r.text("title", 255, source=context, path="context.title",
                                too_long="Le titre ne doit pas dépasser 255 caractères."),
                "description": r.text("description", 5000, source=context, path="context.description",
                                      too_long="La description ne doit pas dépasser 5 000 caractères."),
            }.items() if v},
        },
        "language": r.language(),
    }


# --------------------------------------------------------------------------- #
# Contrôle et nettoyage des réponses
# --------------------------------------------------------------------------- #
def _fail(reason: str):
    raise claude.AIFailed(reason)


def _course_plan_result(raw: dict, data: dict) -> dict:
    sections = []
    for section in (raw.get("sections") or [])[: data["sections_count"]]:
        if not isinstance(section, dict):
            continue
        lessons = []
        for lesson in (section.get("lessons") or [])[: data["lessons_per_section"]]:
            if isinstance(lesson, dict) and clean_text(lesson.get("title"), 255):
                lessons.append({
                    "title": clean_text(lesson.get("title"), 255),
                    "duration": clean_text(lesson.get("duration"), 64),
                })
        title = clean_text(section.get("title"), 255)
        if title and lessons:
            sections.append({
                "title": title,
                "description": clean_text(section.get("description"), 2000, multiline=True),
                "lessons": lessons,
            })
    title = clean_text(raw.get("title"), 255)
    if not title or not sections:
        _fail("plan_incomplete")
    level = raw.get("level") if raw.get("level") in LEVELS else (data.get("level") or "beginner")
    category = raw.get("category") if raw.get("category") in (data.get("categories") or []) else ""
    return {
        "title": title,
        "short_description": clean_text(raw.get("short_description"), 500),
        "description": clean_text(raw.get("description"), 5000, multiline=True),
        "objectives": clean_list(raw.get("objectives"), max_items=10),
        "prerequisites": clean_list(raw.get("prerequisites"), max_items=10),
        "level": level,
        "category": category,
        "sections": sections,
    }


def _course_lesson_result(raw: dict, data: dict) -> dict:
    body = clean_html(raw.get("content_body"))
    if not html_has_text(body):
        _fail("empty_lesson")
    return {"content_body": body, "duration": clean_text(raw.get("duration"), 64) or "15 min"}


def _quiz_question(raw: Any, allowed_types: list[str]) -> dict | None:
    """Une question au format de TestQuestionWriteSerializer, ou None si inutilisable."""
    from apps.courses.serializers import TestQuestionWriteSerializer

    if not isinstance(raw, dict):
        return None
    text = clean_text(raw.get("question_text"), 2000, multiline=True)
    qtype = raw.get("question_type")
    if not text or qtype not in allowed_types:
        return None
    try:
        points = int(raw.get("points") or 1)
    except (TypeError, ValueError):
        points = 1
    points = min(max(points, 1), 10)
    if qtype == "essay":
        options: list = []
    else:
        options = []
        for option in raw.get("options") or []:
            if not isinstance(option, dict):
                return None
            option_text = clean_text(option.get("text"), 500)
            if not option_text:
                return None
            options.append({"text": option_text, "is_correct": option.get("is_correct") is True})
        # Choix multiple : au moins 2 options et exactement une bonne réponse.
        if not 2 <= len(options) <= 8 or sum(1 for o in options if o["is_correct"]) != 1:
            return None
        if len({o["text"].lower() for o in options}) != len(options):
            return None
    question = {
        "question_text": text,
        "question_type": qtype,
        "options": options,
        "correct_answer_data": None,
        "points": points,
    }
    serializer = TestQuestionWriteSerializer(data=question)
    if not serializer.is_valid():
        return None
    return question


def _course_quiz_result(raw: dict, data: dict) -> dict:
    questions = []
    for item in raw.get("questions") or []:
        question = _quiz_question(item, data["question_types"])
        if question:
            questions.append(question)
        if len(questions) >= data["questions_count"]:
            break
    if not questions:
        _fail("no_valid_question")
    return {"questions": questions}


def _section_edit_result(raw: dict, data: dict) -> dict:
    section = raw.get("section") if isinstance(raw.get("section"), dict) else {}
    lessons_raw = section.get("lessons")
    expected = data["section"]["lessons"]
    # Même nombre de leçons, même ordre : sinon la proposition est inutilisable.
    if not isinstance(lessons_raw, list) or len(lessons_raw) != len(expected):
        _fail("lesson_count_mismatch")
    lessons = []
    for index, lesson in enumerate(lessons_raw):
        if not isinstance(lesson, dict):
            _fail("lesson_invalid")
        lessons.append({
            "title": clean_text(lesson.get("title"), 255) or expected[index]["title"],
            "content_body": clean_html(lesson.get("content_body")),
        })
    return {
        "section": {
            "title": clean_text(section.get("title"), 255) or data["section"]["title"],
            "text_content": clean_html(section.get("text_content")),
            "lessons": lessons,
        }
    }


def _article_result(raw: dict, data: dict) -> dict:
    title = clean_text(raw.get("title"), 255)
    body = clean_html(raw.get("content_body"))
    if not title or not html_has_text(body):
        _fail("article_incomplete")
    tags = []
    for tag in clean_list(raw.get("tags"), max_items=10, max_length=50):
        if tag.lower() not in tags:
            tags.append(tag.lower())
    return {
        "title": title,
        # L'éditeur d'articles limite la description à 300 caractères.
        "description": clean_text(raw.get("description"), ARTICLE_DESCRIPTION_MAX, multiline=True),
        "content_body": body,
        "tags": tags,
    }


def _field_edit_result(raw: dict, data: dict) -> dict:
    fmt = data["field"]["format"]
    value = raw.get("value")
    if fmt == "list":
        if not isinstance(value, list):
            _fail("field_format")
        return {"value": clean_list(value, max_items=50, max_length=1000)}
    if not isinstance(value, str):
        _fail("field_format")
    if fmt == "html":
        return {"value": clean_html(value)}
    multiline = "\n" in (data["field"]["value"] or "") or len(data["field"]["value"] or "") > 200
    return {"value": clean_text(value, FIELD_MAX_CHARS, multiline=multiline)}


# --------------------------------------------------------------------------- #
# Actions
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class ActionSpec:
    read_input: Callable[[_Reader], dict]
    prompt: Callable[[dict], str]
    schema: Callable[[dict], dict]
    check_result: Callable[[dict, dict], dict]
    max_tokens: int
    effort: str
    target_label: Callable[[dict], str]


SPECS: dict[str, ActionSpec] = {
    AIAction.COURSE_PLAN: ActionSpec(
        _course_plan_input, prompts.course_plan, lambda d: prompts.COURSE_PLAN_SCHEMA,
        _course_plan_result, 16000, "medium", lambda d: d["topic"],
    ),
    AIAction.COURSE_LESSON: ActionSpec(
        _course_lesson_input, prompts.course_lesson, lambda d: prompts.COURSE_LESSON_SCHEMA,
        _course_lesson_result, 16000, "medium",
        lambda d: f"{d['course'].get('title', '')} — {d['lesson_title']}",
    ),
    AIAction.COURSE_QUIZ: ActionSpec(
        _course_quiz_input, prompts.course_quiz, lambda d: prompts.quiz_schema(d["question_types"]),
        _course_quiz_result, 12000, "medium",
        lambda d: " — ".join(x for x in (d["course_title"], d.get("scope_title")) if x),
    ),
    AIAction.SECTION_EDIT: ActionSpec(
        _section_edit_input, prompts.section_edit, lambda d: prompts.SECTION_EDIT_SCHEMA,
        _section_edit_result, 32000, "medium",
        lambda d: " — ".join(x for x in (d["course"].get("title"), d["section"]["title"]) if x),
    ),
    AIAction.ARTICLE: ActionSpec(
        _article_input, prompts.article, lambda d: prompts.ARTICLE_SCHEMA,
        _article_result, 16000, "medium", lambda d: d["topic"],
    ),
    AIAction.FIELD_EDIT: ActionSpec(
        _field_edit_input, prompts.field_edit, lambda d: prompts.field_schema(d["field"]["format"]),
        _field_edit_result, 8000, "low",
        lambda d: " — ".join(x for x in (d["context"].get("title"), d["field"]["label"]) if x),
    ),
}

GENERATION_ACTIONS = tuple(SPECS)


def read_input(action: str, raw_input: Any) -> dict:
    """Valide ``input`` (lève InputErrors avec des messages français)."""
    if not isinstance(raw_input, dict):
        raise InputErrors({"input": ["Demande invalide."]})
    reader = _Reader(raw_input)
    data = SPECS[action].read_input(reader)
    reader.finish()
    return data


def target_label(action: str, data: dict) -> str:
    return clean_text(SPECS[action].target_label(data), 255)


def run(action: str, data: dict, *, simulate: bool) -> claude.Completion:
    """Appelle Claude (ou la simulation) puis contrôle la réponse."""
    spec = SPECS[action]
    if simulate:
        completion = simulation.complete(action, data)
    else:
        completion = claude.complete(
            action=action,
            system=prompts.SYSTEM_PROMPT,
            prompt=spec.prompt(data),
            schema=spec.schema(data),
            max_tokens=spec.max_tokens,
            effort=spec.effort,
        )
    try:
        completion.data = spec.check_result(completion.data, data)
    except claude.AIError as exc:
        exc.request_id = exc.request_id or completion.request_id
        raise
    return completion
