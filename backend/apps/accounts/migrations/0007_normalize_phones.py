"""Store existing phone numbers as "+<country code><number>" (same form as new sign-ups)."""
import re

from django.db import migrations

_SEPARATORS = re.compile(r"[\s.\-()/]")
_E164 = re.compile(r"^\+[1-9]\d{7,14}$")


def _normalize(value):
    compact = _SEPARATORS.sub("", value or "")
    if compact.startswith("00"):
        compact = "+" + compact[2:]
    elif compact and not compact.startswith("+"):
        compact = "+" + compact
    return compact if _E164.match(compact) else None


def normalize_phones(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    taken = set(User.objects.exclude(phone__isnull=True).values_list("phone", flat=True))
    for user in User.objects.exclude(phone__isnull=True).only("id", "phone"):
        if user.phone == "":
            User.objects.filter(pk=user.pk).update(phone=None)
            continue
        new = _normalize(user.phone)
        # Unknown format, or another account already uses that form: left as is.
        if not new or new == user.phone or new in taken:
            continue
        taken.discard(user.phone)
        taken.add(new)
        User.objects.filter(pk=user.pk).update(phone=new)


class Migration(migrations.Migration):
    dependencies = [("accounts", "0006_user_notification_preferences")]

    operations = [migrations.RunPython(normalize_phones, migrations.RunPython.noop)]
