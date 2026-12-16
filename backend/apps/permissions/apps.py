from django.apps import AppConfig


class PermissionsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.permissions"
    label = "app_permissions"  # avoid clash with django.contrib.auth.permissions
    verbose_name = "Rôles et permissions"
