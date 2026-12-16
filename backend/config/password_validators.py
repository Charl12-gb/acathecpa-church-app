"""
Règles de mot de passe (settings.AUTH_PASSWORD_VALIDATORS) avec des messages
français simples.

Ce sont les règles de Django ; seuls les textes changent (ceux de Django parlent
par exemple du « champ « email » » ou du « champ « name » »). Elles s'appliquent
partout où validate_password() est appelée : inscription, changement et
réinitialisation du mot de passe, premier mot de passe d'un compte invité,
création ou modification d'un compte par l'administration.
"""
from __future__ import annotations

from django.contrib.auth import password_validation as django_rules
from django.core.exceptions import ValidationError


class _FrenchMessage:
    """Relance l'erreur de la règle de Django avec le message de la classe."""

    def message(self) -> str:  # pragma: no cover - redéfini par chaque règle
        raise NotImplementedError

    def validate(self, password, user=None):
        try:
            super().validate(password, user)  # type: ignore[misc]
        except ValidationError as exc:
            raise ValidationError(self.message(), code=exc.code) from None


class MinimumLengthValidator(_FrenchMessage, django_rules.MinimumLengthValidator):
    def message(self) -> str:
        return f"Le mot de passe doit contenir au moins {self.min_length} caractères."

    def get_help_text(self):
        return f"Au moins {self.min_length} caractères."


class UserAttributeSimilarityValidator(_FrenchMessage, django_rules.UserAttributeSimilarityValidator):
    def message(self) -> str:
        return "Le mot de passe ressemble trop à vos informations personnelles (nom, email ou téléphone)."

    def get_help_text(self):
        return "Pas trop proche de votre nom, de votre email ou de votre téléphone."


class CommonPasswordValidator(_FrenchMessage, django_rules.CommonPasswordValidator):
    def message(self) -> str:
        return "Ce mot de passe est trop courant : choisissez-en un plus difficile à deviner."

    def get_help_text(self):
        return "Pas un mot de passe courant."


class NumericPasswordValidator(_FrenchMessage, django_rules.NumericPasswordValidator):
    def message(self) -> str:
        return "Le mot de passe ne doit pas contenir que des chiffres."

    def get_help_text(self):
        return "Pas uniquement des chiffres."
