"""Libellé de « create_live_session » : un professeur peut aussi créer une
session ouverte à tous, sans formation (même mécanisme que 0004_french_labels).

Copie autonome du libellé de apps/permissions/labels.py au moment de l'écriture.
"""
from django.db import migrations

OLD_TITLE = "Créer une session en direct (ses cours)"
NEW_TITLE = "Créer une session en direct (ses formations ou ouverte à tous)"


def rename(apps, schema_editor):
    Permission = apps.get_model("app_permissions", "Permission")
    Permission.objects.filter(permission="create_live_session").update(title=NEW_TITLE)


def restore(apps, schema_editor):
    Permission = apps.get_model("app_permissions", "Permission")
    Permission.objects.filter(permission="create_live_session", title=NEW_TITLE).update(title=OLD_TITLE)


class Migration(migrations.Migration):
    dependencies = [("app_permissions", "0006_french_override_types")]

    operations = [migrations.RunPython(rename, restore)]
