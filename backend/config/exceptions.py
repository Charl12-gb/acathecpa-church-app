"""
Gestionnaire d'erreurs de l'API (REST_FRAMEWORK["EXCEPTION_HANDLER"]).

Les messages par défaut de DRF sont déjà en français (LANGUAGE_CODE = "fr-fr"),
sauf deux cas que l'on traduit ici :
- « introuvable » : get_object_or_404 de Django lève Http404 avec un texte anglais
  (« No Course matches the given query. ») ; on le remplace par un message
  français propre à chaque modèle ;
- jeton de connexion invalide ou périmé (simplejwt) : messages techniques en
  anglais remplacés par « Votre session a expiré ».
"""
from __future__ import annotations

import re

from django.http import Http404
from rest_framework import exceptions
from rest_framework.views import exception_handler as drf_exception_handler
from rest_framework_simplejwt.exceptions import AuthenticationFailed as JWTAuthenticationFailed
from rest_framework_simplejwt.exceptions import InvalidToken

DEFAULT_NOT_FOUND = "Élément introuvable."

# Nom de la classe du modèle → message affiché tel quel aux utilisateurs.
NOT_FOUND_MESSAGES = {
    "AuditLog": "Cette entrée du journal d'audit est introuvable.",
    "Category": "Cette catégorie est introuvable.",
    "Certificate": "Ce certificat est introuvable.",
    "CertificateSettings": "Les réglages des certificats sont introuvables.",
    "ContactMessage": "Ce message est introuvable.",
    "Content": "Ce contenu est introuvable.",
    "Course": "Cette formation est introuvable.",
    "CourseLesson": "Cette leçon est introuvable.",
    "CourseSection": "Cette section est introuvable.",
    "CourseTest": "Ce quiz est introuvable.",
    "Enrollment": "Cette inscription est introuvable.",
    "LiveSession": "Cette session en direct est introuvable.",
    "LiveSessionAttendance": "Cette participation à la session est introuvable.",
    "Payment": "Ce paiement est introuvable.",
    "Permission": "Cette permission est introuvable.",
    "ProfessorProfile": "Ce profil de formateur est introuvable.",
    "Role": "Ce rôle est introuvable.",
    "RolePermission": "Cette permission du rôle est introuvable.",
    "TeamMember": "Ce membre de l'équipe est introuvable.",
    "TestQuestion": "Cette question est introuvable.",
    "User": "Cet utilisateur est introuvable.",
    "UserPermission": "Cette permission de l'utilisateur est introuvable.",
}

SESSION_EXPIRED = "Votre session a expiré : reconnectez-vous."
# Codes d'erreur de simplejwt (et de config.auth_tokens) → message français.
JWT_MESSAGES = {
    "user_inactive": "Ce compte est désactivé. Contactez l'administration pour le réactiver.",
    "user_not_found": "Compte introuvable : reconnectez-vous.",
    "password_changed": "Votre mot de passe a été modifié : reconnectez-vous.",
}

# Texte de django.shortcuts.get_object_or_404 (jamais traduit par Django).
_DJANGO_NOT_FOUND = re.compile(r"^No (\w+) matches the given query\.?$")


def not_found_message(model_name: str | None) -> str:
    return NOT_FOUND_MESSAGES.get(model_name or "", DEFAULT_NOT_FOUND)


def _view_model_name(context) -> str | None:
    """Modèle de la vue (vues génériques DRF), quand le 404 ne le précise pas."""
    view = (context or {}).get("view")
    queryset = getattr(view, "queryset", None)
    model = getattr(queryset, "model", None)
    return model.__name__ if model is not None else None


def _french_not_found(exc: Exception, context) -> exceptions.NotFound | None:
    """NotFound au message français, ou None si le message est déjà rédigé par l'app."""
    if isinstance(exc, Http404):
        text = str(exc.args[0]) if exc.args else ""
    elif isinstance(exc, exceptions.NotFound):
        text = str(exc.detail)
    else:
        return None

    match = _DJANGO_NOT_FOUND.match(text.strip())
    if match:
        return exceptions.NotFound(not_found_message(match.group(1)))
    # Http404 sans texte, ou NotFound() sans message (« Pas trouvé. ») :
    # le modèle de la vue, s'il est connu, donne un message plus précis.
    if not text or text == str(exceptions.NotFound.default_detail):
        return exceptions.NotFound(not_found_message(_view_model_name(context)))
    if isinstance(exc, Http404):
        return exceptions.NotFound(text)
    return None


def api_exception_handler(exc, context):
    replacement = _french_not_found(exc, context)
    if replacement is not None:
        exc = replacement

    response = drf_exception_handler(exc, context)
    if response is None:
        return None

    if isinstance(exc, (InvalidToken, JWTAuthenticationFailed)):
        # Le détail technique (type de jeton, « Token is invalid »…) n'intéresse
        # personne : l'application propose simplement de se reconnecter.
        code = response.data.get("code") if isinstance(response.data, dict) else None
        response.data = {"detail": JWT_MESSAGES.get(code or "", SESSION_EXPIRED)}
        if code:
            response.data["code"] = code
    return response
