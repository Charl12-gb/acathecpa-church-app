"""Assistant IA : deux nouvelles permissions.

- use_ai_assistant (« Utiliser l'assistant IA ») : professeur, administrateur,
  super administrateur ;
- manage_ai_settings (« Gérer l'assistant IA : abonnements et coûts ») :
  administrateur, super administrateur.

Sur une base neuve (rôles absents), seed_permissions crée tout. Copie autonome
des libellés de apps/permissions/labels.py au moment de l'écriture.
"""
from django.db import migrations

CATEGORY = "Assistant IA"
PERMISSIONS = {
    "use_ai_assistant": ("Utiliser l'assistant IA", ("professor", "admin", "super_admin")),
    "manage_ai_settings": ("Gérer l'assistant IA : abonnements et coûts", ("admin", "super_admin")),
}


def grant(apps, schema_editor):
    Role = apps.get_model("app_permissions", "Role")
    Permission = apps.get_model("app_permissions", "Permission")
    RolePermission = apps.get_model("app_permissions", "RolePermission")
    roles = {role.name: role for role in Role.objects.all()}
    if not roles:
        return  # base neuve : seed_permissions créera rôles, permissions et liens
    for code, (title, role_names) in PERMISSIONS.items():
        perm, _ = Permission.objects.get_or_create(
            permission=code, defaults={"title": title, "category": CATEGORY}
        )
        for name in role_names:
            if name in roles:
                RolePermission.objects.get_or_create(role=roles[name], permission=perm)


def remove(apps, schema_editor):
    Permission = apps.get_model("app_permissions", "Permission")
    Permission.objects.filter(permission__in=list(PERMISSIONS)).delete()


class Migration(migrations.Migration):
    dependencies = [("app_permissions", "0008_remove_public_read_permissions")]

    operations = [migrations.RunPython(grant, remove)]
