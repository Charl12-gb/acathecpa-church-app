"""
Mode simulation (AI_PROVIDER=simulation, développement seulement) : réponses
fictives réalistes, sans appel à Claude, pour les essais locaux et les captures
de la documentation.

Pour voir les écrans d'erreur, écrivez dans le sujet, la consigne ou les
précisions : « [refus] » (Claude décline), « [echec] » (réponse inutilisable)
ou « [indisponible] » (service injoignable). Les crédits sont alors rendus.
"""
from __future__ import annotations

import html
import json
import random
import time

from django.conf import settings

from . import claude
from .models import AIAction

# Versets cités mot pour mot (Louis Segond 1910).
VERSES = [
    ("Psaumes 119:105", "Ta parole est une lampe à mes pieds, Et une lumière sur mon sentier."),
    ("Jean 3:16", "Car Dieu a tant aimé le monde qu'il a donné son Fils unique, afin que quiconque croit en lui "
                  "ne périsse point, mais qu'il ait la vie éternelle."),
    ("Romains 12:2", "Ne vous conformez pas au siècle présent, mais soyez transformés par le renouvellement de "
                     "l'intelligence, afin que vous discerniez quelle est la volonté de Dieu, ce qui est bon, "
                     "agréable et parfait."),
    ("Josué 1:8", "Que ce livre de la loi ne s'éloigne point de ta bouche ; médite-le jour et nuit, pour agir "
                  "fidèlement selon tout ce qui y est écrit ; car c'est alors que tu auras du succès dans tes "
                  "entreprises, c'est alors que tu réussiras."),
    ("Matthieu 5:14", "Vous êtes la lumière du monde. Une ville située sur une montagne ne peut être cachée ;"),
]

SECTION_PATTERNS = [
    ("Introduction : les enjeux du thème", "Situer le thème, son importance pour la foi et pour la vie de l'Église."),
    ("Les fondements bibliques", "Les principaux passages de l'Ancien et du Nouveau Testament, lus dans leur contexte."),
    ("Le contexte historique", "Le monde des premiers lecteurs : culture, langue et situation des communautés."),
    ("Lire et interpréter les textes", "Une méthode simple pour lire, comprendre et expliquer les passages clés."),
    ("Les grandes questions théologiques", "Ce que les textes enseignent sur Dieu, sur l'être humain et sur le salut."),
    ("Dans la vie de l'Église", "Comment ce thème nourrit la prédication, la louange et l'accompagnement des fidèles."),
    ("Vie personnelle et témoignage", "Mettre en pratique : prière, discipline personnelle et témoignage au quotidien."),
    ("Regards croisés des traditions chrétiennes", "Les principales lectures, présentées avec respect et sans trancher."),
    ("Transmettre à d'autres", "Préparer une étude biblique ou un enseignement simple à partir du cours."),
    ("Études de cas", "Des situations concrètes de la vie d'Église en Afrique de l'Ouest, à discuter."),
    ("Approfondissement", "Pour aller plus loin : passages complémentaires et questions ouvertes."),
    ("Synthèse et évaluation", "Récapituler l'essentiel et vérifier ses acquis."),
]

LESSON_PATTERNS = [
    "Vue d'ensemble", "Les textes essentiels", "Mots et notions clés", "Lecture suivie d'un passage",
    "Ce que le texte enseigne", "Questions fréquentes", "Mise en pratique", "Pour méditer",
]


def _e(text: str) -> str:
    """Texte de la personne placé dans du HTML."""
    return html.escape(text or "", quote=False)


def _maybe_fail(*texts: str) -> None:
    joined = " ".join(t for t in texts if isinstance(t, str)).lower()
    if "[refus]" in joined:
        raise claude.AIRefused("simulation")
    if "[echec]" in joined or "[échec]" in joined:
        raise claude.AIFailed("simulation")
    if "[indisponible]" in joined:
        raise claude.AIUnavailable("simulation")


def _subject(text: str) -> str:
    text = (text or "").strip().rstrip(".")
    return text[:1].lower() + text[1:] if text and not text[:2].isupper() else text


def _title(text: str) -> str:
    text = (text or "").strip().rstrip(".")
    return (text[:1].upper() + text[1:])[:120] if text else "Cours sans titre"


def _verse(seed: int) -> tuple[str, str]:
    return VERSES[seed % len(VERSES)]


def _lesson_html(course_title: str, lesson_title: str, seed: int, english: bool = False) -> str:
    ref, text = _verse(seed)
    if english:
        return (
            f"<p>This lesson, part of the course <em>{_e(course_title)}</em>, introduces "
            f"<strong>{_e(lesson_title.lower())}</strong>.</p>"
            "<h2>Key ideas</h2><ul><li>Read the text in its context.</li><li>Identify the main teaching."
            "</li><li>Apply it to daily life.</li></ul><h2>For reflection</h2>"
            "<ol><li>What does this passage teach about God?</li><li>How can I live it this week?</li></ol>"
        )
    return (
        f"<p>Dans cette leçon du cours <em>{_e(course_title)}</em>, nous abordons "
        f"<strong>{_e(_subject(lesson_title))}</strong>. L'objectif est de comprendre ce que l'Écriture enseigne, "
        "puis de voir comment cela éclaire notre vie de foi et notre service dans l'Église.</p>"
        "<h2>1. Lire le texte dans son contexte</h2>"
        "<p>Avant toute explication, il faut lire attentivement le passage : qui parle, à qui, dans quelle "
        "situation ? Cette première étape évite de faire dire au texte ce qu'il ne dit pas.</p>"
        f"<blockquote>« {text} » ({ref})</blockquote>"
        "<h2>2. Ce que le texte enseigne</h2>"
        "<p>Trois idées principales se dégagent :</p>"
        "<ul><li><strong>Dieu prend l'initiative</strong> : il se révèle et appelle.</li>"
        "<li><strong>La foi répond</strong> : elle écoute, fait confiance et obéit.</li>"
        "<li><strong>La communauté accompagne</strong> : on grandit ensemble, dans l'Église.</li></ul>"
        "<h2>3. Pour la vie de tous les jours</h2>"
        "<p>Au marché, au travail ou en famille, cet enseignement se vit dans des gestes simples : "
        "prendre le temps de lire la Parole, pardonner, encourager un frère ou une sœur.</p>"
        "<h3>Questions de réflexion</h3>"
        "<ol><li>Qu'est-ce qui m'a le plus marqué dans cette leçon ?</li>"
        "<li>Quel changement concret puis-je faire cette semaine ?</li>"
        "<li>Avec qui puis-je partager ce que j'ai appris ?</li></ol>"
    )


def _course_plan(data: dict, rng: random.Random) -> dict:
    topic = data["topic"]
    sections = []
    patterns = SECTION_PATTERNS[: data["sections_count"]]
    while len(patterns) < data["sections_count"]:
        patterns.append(SECTION_PATTERNS[len(patterns) % len(SECTION_PATTERNS)])
    for index, (title, description) in enumerate(patterns):
        lessons = []
        for lesson_index in range(data["lessons_per_section"]):
            lesson_title = LESSON_PATTERNS[(index + lesson_index) % len(LESSON_PATTERNS)]
            lessons.append({
                "title": f"{lesson_title} — {title.split(' : ')[0].lower()}" if lesson_index else lesson_title,
                "duration": rng.choice(["10 min", "15 min", "20 min", "25 min"]),
            })
        sections.append({
            "title": title,
            "description": description,
            "lessons": lessons,
        })
    audience = _subject(data.get("audience") or "") or "les étudiants et les responsables d'Église"
    categories = data.get("categories") or []
    return {
        "title": _title(topic),
        "short_description": f"Un parcours pas à pas sur le thème « {_title(topic)} », à la lumière de l'Écriture.",
        "description": (
            f"Ce cours propose une étude progressive du thème « {_title(topic)} », pensée pour le public "
            f"suivant : {audience}.\n\n"
            "Chaque section part des textes bibliques, les replace dans leur contexte, puis en tire des "
            "enseignements pour la vie personnelle et la vie de l'Église.\n\n"
            "Des questions de réflexion et des quiz permettent de vérifier ses acquis à chaque étape."
        ),
        "objectives": [
            f"Expliquer les notions clés du thème « {_title(topic)} »",
            "Situer les principaux passages bibliques dans leur contexte",
            "Distinguer les grandes lectures des traditions chrétiennes",
            "Appliquer l'enseignement reçu à la vie personnelle et communautaire",
        ],
        "prerequisites": ["Savoir lire une référence biblique (livre, chapitre, verset)"],
        "level": data.get("level") or "beginner",
        "category": categories[0] if categories else "",
        "sections": sections,
    }


def _course_quiz(data: dict, rng: random.Random) -> dict:
    lessons = data.get("lessons") or [{"title": data.get("scope_title") or data["course_title"], "content": ""}]
    questions = []
    types = data["question_types"]
    for index in range(data["questions_count"]):
        lesson = lessons[index % len(lessons)]
        qtype = types[index % len(types)]
        if qtype == "essay":
            questions.append({
                "question_text": f"Expliquez avec vos mots ce que la leçon « {lesson['title']} » vous a appris, "
                                 "et comment vous pourriez le mettre en pratique.",
                "question_type": "essay",
                "options": [],
                "points": 1,
            })
            continue
        if index % 3 == 2:
            questions.append({
                "question_text": f"Vrai ou faux : la leçon « {lesson['title']} » invite à lire chaque passage "
                                 "dans son contexte.",
                "question_type": "multiple_choice",
                "options": [{"text": "Vrai", "is_correct": True}, {"text": "Faux", "is_correct": False}],
                "points": 1,
            })
            continue
        ref, _text = _verse(index)
        options = [
            {"text": "Lire le passage dans son contexte avant de l'expliquer", "is_correct": True},
            {"text": "Choisir un verset isolé qui confirme son opinion", "is_correct": False},
            {"text": "Ignorer le livre biblique d'où vient le passage", "is_correct": False},
            {"text": "Remplacer le texte par une histoire personnelle", "is_correct": False},
        ]
        rng.shuffle(options)
        questions.append({
            "question_text": f"Selon la leçon « {lesson['title']} », quelle est la bonne démarche pour "
                             f"comprendre un passage comme {ref} ?",
            "question_type": "multiple_choice",
            "options": options,
            "points": 1,
        })
    return {"questions": questions}


def _section_edit(data: dict) -> dict:
    section = data["section"]
    instruction = data["instruction"]
    lessons = []
    for lesson in section["lessons"]:
        body = lesson.get("content_body") or ""
        lessons.append({
            "title": lesson["title"],
            "content_body": (
                (body if body.strip().startswith("<") else f"<p>{_e(body)}</p>" if body.strip() else "")
                + "<p><strong>À retenir :</strong> cette leçon a été revue selon la consigne "
                f"« {_e(instruction[:120])} ».</p>"
            ),
        })
    intro = section.get("text_content") or ""
    return {
        "section": {
            "title": section["title"],
            "text_content": intro or (
                "<p>Cette section présente l'essentiel en quelques leçons courtes, "
                "avec des exemples et des questions pour réfléchir.</p>"
            ),
            "lessons": lessons,
        }
    }


def _article(data: dict) -> dict:
    topic = data["topic"]
    paragraphs = {"court": 3, "moyen": 6, "long": 10}[data["length"]]
    ref, text = _verse(len(topic))
    parts = [
        f"<p>Que nous dit la Bible sur le thème « {_e(_title(topic))} » ? La question revient souvent dans nos Églises, "
        "dans les groupes de jeunes comme dans les familles. Cet article propose quelques repères simples.</p>",
        f"<blockquote>« {text} » ({ref})</blockquote>",
    ]
    headings = ["Ce que dit l'Écriture", "Ce que cela change pour nous", "Dans la vie de l'Église",
                "Quelques pièges à éviter", "Pour aller plus loin"]
    for index in range(paragraphs):
        if index % 2 == 0:
            parts.append(f"<h2>{headings[(index // 2) % len(headings)]}</h2>")
        parts.append(
            "<p>Lire les textes dans leur contexte, prier avant d'étudier et en parler avec d'autres croyants "
            "sont trois habitudes qui aident à grandir. La foi se nourrit de la Parole et se vit dans des "
            "gestes simples : accueillir, pardonner, servir.</p>"
        )
    parts.append("<h2>Conclusion</h2><p>Prenons le temps, cette semaine, de méditer un passage et de le "
                 "partager avec un proche.</p>")
    return {
        "title": _title(topic),
        "description": f"Quelques repères bibliques sur le thème « {_title(topic)} », pour en vivre au quotidien.",
        "content_body": "".join(parts),
        "tags": ["bible", "vie chrétienne", "enseignement"],
    }


def _field_edit(data: dict) -> dict:
    field = data["field"]
    value = field["value"]
    if field["format"] == "list":
        items = list(value) or ["Premier point à préciser"]
        return {"value": items + ["Mettre en pratique ce qui a été appris"]}
    if field["format"] == "html":
        base = value if value.strip() else "<p>Texte proposé par l'assistant.</p>"
        return {"value": base + "<p><em>Version revue selon votre consigne.</em></p>"}
    text = value.strip() or "Texte proposé par l'assistant"
    text = text[:1].upper() + text[1:]
    if not text.endswith((".", "!", "?", "»")):
        text += "."
    return {"value": text}


def complete(action: str, data: dict) -> claude.Completion:
    _maybe_fail(
        data.get("topic", ""), data.get("notes", ""), data.get("instruction", ""),
        data.get("lesson_title", ""), data.get("course_title", ""),
    )
    # Un court délai, comme une vraie rédaction.
    time.sleep(getattr(settings, "AI_SIMULATION_DELAY_SECONDS", 1.5))
    rng = random.Random(json.dumps(data, sort_keys=True, ensure_ascii=False))
    english = data.get("language") == "en"
    if action == AIAction.COURSE_PLAN:
        result = _course_plan(data, rng)
    elif action == AIAction.COURSE_LESSON:
        course_title = data["course"].get("title", "")
        result = {
            "content_body": _lesson_html(course_title, data["lesson_title"], rng.randint(0, 99), english),
            "duration": rng.choice(["15 min", "20 min", "25 min"]),
        }
    elif action == AIAction.COURSE_QUIZ:
        result = _course_quiz(data, rng)
    elif action == AIAction.SECTION_EDIT:
        result = _section_edit(data)
    elif action == AIAction.ARTICLE:
        result = _article(data)
    else:
        result = _field_edit(data)
    tokens = {
        "input_tokens": rng.randint(900, 2500),
        "output_tokens": rng.randint(600, 3500),
        "cache_read_tokens": 700,
        "cache_write_tokens": 0,
    }
    return claude.Completion(data=result, model="simulation", request_id="", tokens=tokens)
