"""
Retire quatre permissions de lecture que l'API ne vérifie jamais : le catalogue
des cours, la fiche d'un cours, la liste et la fiche des articles et podcasts
sont publics (visiteurs compris). Les cocher ou les décocher dans « Rôles et
permissions » n'avait aucun effet :
  - view_any_course_listing (« Voir le catalogue »),
  - view_course_detail (« Voir la fiche d'un cours »),
  - view_any_content (« Voir les contenus publiés »),
  - view_content (« Voir les contenus »).
Ce qu'on voit à l'intérieur d'un cours (sections, leçons, tests) reste réglé
par les permissions de section, de leçon et de test, et par l'inscription.

Les liens vers les rôles et les dérogations de ces permissions partent avec elles.
"""
from django.db import migrations

REMOVED = ("view_any_course_listing", "view_course_detail", "view_any_content", "view_content")


def remove(apps, schema_editor):
    Permission = apps.get_model("app_permissions", "Permission")
    Permission.objects.filter(permission__in=REMOVED).delete()


class Migration(migrations.Migration):
    dependencies = [("app_permissions", "0007_live_session_label")]

    operations = [migrations.RunPython(remove, migrations.RunPython.noop)]
