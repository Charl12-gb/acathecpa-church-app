"""Coûts par défaut des actions de l'assistant IA (contrat). L'administration les
change ensuite dans « Assistant IA » ; aucun abonnement n'est créé ici : c'est
l'administration qui les crée.

Copie autonome des valeurs de apps/ai_assist/models.py au moment de l'écriture.
"""
from django.db import migrations

DEFAULT_COSTS = {
    "course_plan": 3,
    "course_lesson": 2,
    "course_quiz": 2,
    "section_edit": 2,
    "article": 3,
    "field_edit": 1,
    "cover_photo": 1,
}


def fill(apps, schema_editor):
    AIActionCost = apps.get_model("ai_assist", "AIActionCost")
    for action, credits in DEFAULT_COSTS.items():
        AIActionCost.objects.get_or_create(action=action, defaults={"credits": credits})


class Migration(migrations.Migration):
    dependencies = [("ai_assist", "0001_initial")]

    operations = [migrations.RunPython(fill, migrations.RunPython.noop)]
