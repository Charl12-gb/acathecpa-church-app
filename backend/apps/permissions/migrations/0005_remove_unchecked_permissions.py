"""
Retire des permissions que l'API ne vérifie nulle part : les cocher ou les
décocher dans « Rôles et permissions » n'avait aucun effet.

- Doublons d'une permission réellement vérifiée : edit_any_user
  (→ edit_any_user_profile_detail), view_any_course / edit_any_course /
  delete_any_course (→ la page « Tous les cours », réservée à l'administration),
  manage_course_content / view_course_content (→ permissions par section, leçon,
  test), edit_content / delete_content (→ un admin modifie et supprime tout contenu).
- Toujours vraies : edit_own_profile, manage_own_account, view_own_profile
  (chacun voit et modifie toujours son propre profil).

Les liens vers les rôles et les dérogations de ces permissions partent avec elles.
"""
from django.db import migrations

REMOVED = (
    "edit_any_user", "edit_own_profile", "manage_own_account", "view_own_profile",
    "view_any_course", "edit_any_course", "delete_any_course",
    "manage_course_content", "view_course_content",
    "edit_content", "delete_content",
)


def remove(apps, schema_editor):
    Permission = apps.get_model("app_permissions", "Permission")
    Permission.objects.filter(permission__in=REMOVED).delete()


class Migration(migrations.Migration):
    dependencies = [("app_permissions", "0004_french_labels")]

    operations = [migrations.RunPython(remove, migrations.RunPython.noop)]
