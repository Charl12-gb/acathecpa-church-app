"""Service helpers for authentication, password reset and account emails."""
from __future__ import annotations

import hashlib
import logging
import re
from datetime import timedelta
from email.utils import formataddr
from typing import Optional

import jwt
from django.conf import settings
from django.core.mail import EmailMessage
from django.utils import timezone

from .models import User

logger = logging.getLogger(__name__)

PASSWORD_RESET_TOKEN_TYPE = "password_reset"
EMAIL_VERIFY_TOKEN_TYPE = "email_verify"
EMAIL_VERIFY_LIFETIME_MINUTES = 7 * 24 * 60
# Accounts created by an administrator: the person chooses their password
# through this link, so it stays valid longer than a "forgot password" link.
INVITATION_LIFETIME_MINUTES = 7 * 24 * 60


# --------------------------------------------------------------------------- #
# Phone numbers
# --------------------------------------------------------------------------- #
PHONE_FORMAT_ERROR = (
    "Numéro de téléphone invalide : indiquez l'indicatif du pays suivi du numéro, "
    "par exemple +229 01 90 00 00 00 (chiffres et espaces uniquement)."
)
_PHONE_SEPARATORS = re.compile(r"[\s.\-()/]")
_PHONE_ALLOWED = re.compile(r"^\+?[\d\s.\-()/]+$")
_E164 = re.compile(r"^\+[1-9]\d{7,14}$")


def normalize_phone(value: Optional[str]) -> Optional[str]:
    """
    "+229 90 00 00 00", "22990000000" or "0022990000000" -> "+22990000000".

    Returns None for an empty value; raises ValueError (French message) when the
    value is not an international number.
    """
    if value is None:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    if not _PHONE_ALLOWED.match(raw):
        raise ValueError(PHONE_FORMAT_ERROR)
    compact = _PHONE_SEPARATORS.sub("", raw)
    if compact.startswith("00"):
        compact = "+" + compact[2:]
    elif not compact.startswith("+"):
        compact = "+" + compact
    if not _E164.match(compact):
        raise ValueError(PHONE_FORMAT_ERROR)
    return compact


def phone_lookup_values(value: str) -> list[str]:
    """Every stored form a typed phone number may match (old rows were not normalised)."""
    raw = (value or "").strip()
    values = {raw} if raw else set()
    try:
        normalized = normalize_phone(raw)
    except ValueError:
        normalized = None
    if normalized:
        values.update({normalized, normalized[1:]})
    return [v for v in values if v]


def get_user_by_email(email: str) -> Optional[User]:
    return User.objects.filter(email__iexact=email).first()


def get_user_by_phone(phone: str) -> Optional[User]:
    values = phone_lookup_values(phone)
    return User.objects.filter(phone__in=values).first() if values else None


def login_identifier(username: str) -> str:
    """Same key for "+229 90…" and "22990…" (used by the login attempt counters)."""
    username = (username or "").strip()
    if "@" in username:
        return username.lower()
    try:
        return normalize_phone(username) or username
    except ValueError:
        return username.lower()


def authenticate_user_flexible(username: str, password: str) -> Optional[User]:
    """Authenticate by email OR phone (with or without +, spaces allowed)."""
    username = (username or "").strip()
    user = get_user_by_email(username) if "@" in username else get_user_by_phone(username)
    if not user or not user.check_password(password):
        return None
    return user


# --------------------------------------------------------------------------- #
# Signed links (password reset, invitation, email confirmation)
# --------------------------------------------------------------------------- #
def _password_fingerprint(user: Optional[User]) -> str:
    """Changes whenever the password changes: makes reset links single-use."""
    return hashlib.sha256((user.password if user else "").encode()).hexdigest()[:16]


def _encode(payload: dict, lifetime_minutes: int) -> str:
    payload = {**payload, "exp": timezone.now() + timedelta(minutes=lifetime_minutes)}
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.SIMPLE_JWT["ALGORITHM"])


def _decode(token: str, token_type: str) -> Optional[dict]:
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.SIMPLE_JWT["ALGORITHM"]])
    except jwt.PyJWTError:
        return None
    return payload if payload.get("type") == token_type else None


def generate_password_reset_token(email: str, lifetime_minutes: Optional[int] = None) -> str:
    return _encode(
        {"sub": email, "type": PASSWORD_RESET_TOKEN_TYPE, "pwd": _password_fingerprint(get_user_by_email(email))},
        lifetime_minutes or settings.PASSWORD_RESET_TOKEN_LIFETIME_MINUTES,
    )


def verify_password_reset_token(token: str) -> Optional[str]:
    payload = _decode(token, PASSWORD_RESET_TOKEN_TYPE)
    if not payload:
        return None
    # Once the password has been changed, the link no longer works.
    if payload.get("pwd") != _password_fingerprint(get_user_by_email(payload.get("sub", ""))):
        return None
    return payload.get("sub")


def generate_email_verification_token(user: User) -> str:
    return _encode({"sub": user.email, "type": EMAIL_VERIFY_TOKEN_TYPE}, EMAIL_VERIFY_LIFETIME_MINUTES)


def verify_email_token(token: str) -> Optional[str]:
    payload = _decode(token, EMAIL_VERIFY_TOKEN_TYPE)
    return payload.get("sub") if payload else None


# --------------------------------------------------------------------------- #
# Emails (all in French, signed with the platform name)
# --------------------------------------------------------------------------- #
def _greeting(user: User) -> str:
    return f"Bonjour {user.name}," if user.name else "Bonjour,"


def _signature() -> str:
    return f"L'équipe {settings.PROJECT_NAME}"


def _duration(minutes: int) -> str:
    if minutes % (24 * 60) == 0:
        days = minutes // (24 * 60)
        return f"{days} jour{'s' if days > 1 else ''}"
    if minutes % 60 == 0:
        hours = minutes // 60
        return f"{hours} heure{'s' if hours > 1 else ''}"
    return f"{minutes} minutes"


def send_verification_email(user: User) -> bool:
    token = generate_email_verification_token(user)
    return send_email(
        subject=f"Confirmez votre adresse email - {settings.PROJECT_NAME}",
        recipient=user.email,
        body=(
            f"{_greeting(user)}\n\n"
            f"Bienvenue sur {settings.PROJECT_NAME} ! Pour confirmer votre adresse email, ouvrez ce lien "
            f"(valable {_duration(EMAIL_VERIFY_LIFETIME_MINUTES)}) :\n"
            f"{settings.FRONTEND_URL}/verify-email?token={token}\n\n"
            f"{_signature()}"
        ),
    )


def send_password_reset_email(user: User) -> bool:
    lifetime = settings.PASSWORD_RESET_TOKEN_LIFETIME_MINUTES
    token = generate_password_reset_token(email=user.email, lifetime_minutes=lifetime)
    return send_email(
        subject=f"Réinitialisation de votre mot de passe - {settings.PROJECT_NAME}",
        recipient=user.email,
        body=(
            f"{_greeting(user)}\n\n"
            f"Une demande de réinitialisation du mot de passe de votre compte {settings.PROJECT_NAME} "
            "vient d'être faite.\n"
            f"Si elle vient de vous, choisissez un nouveau mot de passe en ouvrant ce lien "
            f"(valable {_duration(lifetime)}) :\n"
            f"{settings.FRONTEND_URL}/reset-password?token={token}\n\n"
            "Si vous n'êtes pas à l'origine de cette demande, ignorez cet email : "
            "votre mot de passe reste inchangé.\n\n"
            f"{_signature()}"
        ),
    )


def send_password_changed_email(user: User, *, from_profile: bool = False) -> bool:
    where = " depuis votre profil" if from_profile else ""
    return send_email(
        subject=f"Votre mot de passe {settings.PROJECT_NAME} a été modifié",
        recipient=user.email,
        body=(
            f"{_greeting(user)}\n\n"
            f"Le mot de passe de votre compte {settings.PROJECT_NAME} vient d'être modifié{where}.\n"
            "Si vous n'êtes pas à l'origine de ce changement, utilisez « Mot de passe oublié » "
            f"({settings.FRONTEND_URL}/forgot-password) et prévenez l'équipe.\n\n"
            f"{_signature()}"
        ),
    )


def send_invitation_email(user: User, invited_by: Optional[User] = None) -> bool:
    """Account created by an administrator: link to choose a password (also confirms the address)."""
    token = generate_password_reset_token(email=user.email, lifetime_minutes=INVITATION_LIFETIME_MINUTES)
    role = getattr(user.role, "name", "") if user.role_id else ""
    role_label = {
        "student": "étudiant", "professor": "formateur", "admin": "administrateur",
        "super_admin": "super administrateur",
    }.get(role, "")
    account = f"un compte {role_label}" if role_label else "un compte"
    return send_email(
        subject=f"Votre compte {settings.PROJECT_NAME} est prêt : choisissez votre mot de passe",
        recipient=user.email,
        body=(
            f"{_greeting(user)}\n\n"
            f"L'équipe {settings.PROJECT_NAME} vient de vous créer {account} sur la plateforme.\n"
            "Pour l'activer, choisissez votre mot de passe en ouvrant ce lien "
            f"(valable {_duration(INVITATION_LIFETIME_MINUTES)}) :\n"
            f"{settings.FRONTEND_URL}/reset-password?token={token}&invitation=1\n\n"
            f"Vous pourrez ensuite vous connecter sur {settings.FRONTEND_URL}/login "
            f"avec l'adresse {user.email}.\n"
            "Si le lien a expiré, utilisez « Mot de passe oublié » sur la page de connexion.\n\n"
            f"{_signature()}"
        ),
    )


def welcome_account_created_by_admin(user: User, *, password_given: bool, invited_by: Optional[User] = None) -> bool:
    """
    Compte créé par un administrateur (pages Utilisateurs et Professeurs).
    Sans mot de passe : l'invitation (lien valable 7 jours vers la page
    « Bienvenue ! ») part. Avec un mot de passe saisi par l'admin : aucun lien,
    l'admin communique lui-même le mot de passe. Renvoie True si l'invitation est partie.
    """
    if password_given or not user.email:
        return False
    return send_invitation_email(user, invited_by=invited_by)


def send_email(
    *, subject: str, recipient: str, body: str, subtype: str = "plain",
    reply_to: Optional[str] = None,
) -> bool:
    """Lightweight wrapper around Django EmailMessage. Returns False if sending failed."""
    if not recipient:
        return False
    msg = EmailMessage(
        subject=subject,
        body=body,
        from_email=formataddr((settings.EMAIL_FROM_NAME or settings.PROJECT_NAME, settings.DEFAULT_FROM_EMAIL)),
        to=[recipient],
        reply_to=[reply_to] if reply_to else None,
    )
    if subtype == "html":
        msg.content_subtype = "html"
    try:
        msg.send(fail_silently=False)
    except Exception as exc:  # noqa: BLE001
        logger.error("Error sending email to %s: %s", recipient, exc)
        return False
    return True
