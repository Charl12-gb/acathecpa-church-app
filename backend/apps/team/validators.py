"""
Validation of what public profiles show (team, professors, accounts):
social links and photos.
"""
from __future__ import annotations

import posixpath
from urllib.parse import unquote, urlparse

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.files.storage import default_storage
from django.core.validators import EmailValidator, URLValidator
from django.http.request import validate_host
from rest_framework import serializers

# Expected site for each network (the host must be this domain or one of its subdomains).
SOCIAL_DOMAINS: dict[str, tuple[str, ...]] = {
    "linkedin": ("linkedin.com",),
    "twitter": ("twitter.com", "x.com"),
    "facebook": ("facebook.com", "fb.com"),
    "instagram": ("instagram.com",),
    "youtube": ("youtube.com", "youtu.be"),
    "github": ("github.com",),
    "orcid": ("orcid.org",),
}

NETWORK_LABELS = {
    "linkedin": "LinkedIn",
    "twitter": "Twitter / X",
    "facebook": "Facebook",
    "instagram": "Instagram",
    "youtube": "YouTube",
    "github": "GitHub",
    "orcid": "ORCID",
    "google_scholar": "Google Scholar",
}

_url_validator = URLValidator(schemes=["http", "https"])
_email_validator = EmailValidator()


def _host_matches(host: str, domains: tuple[str, ...]) -> bool:
    return any(host == d or host.endswith(f".{d}") for d in domains)


def clean_social_links(value):
    """
    Each link must be a full http(s) address on the right site (a LinkedIn link
    on linkedin.com…); the "email" entry must be an email address.
    Empty entries are allowed. Errors are reported per network.
    """
    if value in (None, ""):
        return {}
    if not isinstance(value, dict):
        raise serializers.ValidationError("Format des réseaux sociaux invalide.")

    cleaned: dict[str, str] = {}
    errors: dict[str, str] = {}
    for key, raw in value.items():
        if raw is None:
            continue
        if not isinstance(raw, str):
            errors[key] = "Valeur invalide."
            continue
        text = raw.strip()
        if not text:
            cleaned[key] = ""
            continue

        if key == "email":
            try:
                _email_validator(text)
            except DjangoValidationError:
                errors[key] = "Adresse email invalide."
                continue
            cleaned[key] = text
            continue

        try:
            _url_validator(text)
        except DjangoValidationError:
            errors[key] = "Lien invalide : saisissez une adresse complète commençant par https://."
            continue

        host = (urlparse(text).hostname or "").lower()
        domains = SOCIAL_DOMAINS.get(key)
        if domains and not _host_matches(host, domains):
            label = NETWORK_LABELS.get(key, key)
            errors[key] = f"Ce lien doit être une adresse {label} ({domains[0]})."
            continue
        if key == "google_scholar" and "scholar.google." not in host:
            errors[key] = "Ce lien doit être une adresse Google Scholar (scholar.google.com)."
            continue
        cleaned[key] = text

    if errors:
        raise serializers.ValidationError(errors)
    return cleaned


# --------------------------------------------------------------------------- #
# Photos (membres de l'équipe, comptes)
# --------------------------------------------------------------------------- #
# Formats d'image acceptés pour une photo (pas de SVG : il peut contenir du code).
PHOTO_EXTENSIONS = ("jpg", "jpeg", "png", "gif", "webp", "avif")
PHOTO_FORMATS_TEXT = "JPG, PNG, GIF, WebP ou AVIF"
PHOTO_MAX_BYTES = 10 * 1024 * 1024

PHOTO_NOT_OURS = (
    "Envoyez la photo depuis ce formulaire : les images d'autres sites ne sont pas acceptées."
)
PHOTO_BAD_FORMAT = f"Format de photo non accepté : choisissez une image {PHOTO_FORMATS_TEXT}."
PHOTO_MISSING = "Cette photo est introuvable sur la plateforme : envoyez-la de nouveau."


def human_size(num_bytes: int) -> str:
    """10485760 -> « 10 Mo », 512000 -> « 500 Ko » (pour les messages)."""
    if num_bytes >= 1024 * 1024:
        value = num_bytes / (1024 * 1024)
        unit = "Mo"
    else:
        value = max(1, round(num_bytes / 1024))
        unit = "Ko"
    text = f"{value:.1f}".rstrip("0").rstrip(".") if isinstance(value, float) else str(value)
    return f"{text.replace('.', ',')} {unit}"


def media_hosts() -> list[str]:
    """
    Domaines de nos médias : ceux de l'API écrits en toutes lettres dans
    ALLOWED_HOSTS (« api.acathecpa.org », ou « .acathecpa.org » pour le domaine
    et ses sous-domaines). Jamais un joker : avec « * », n'importe quel site
    passerait pour le nôtre. Sans domaine écrit, seule une adresse relative
    (/media/uploads/…) est acceptée.
    """
    return [host for host in settings.ALLOWED_HOSTS if host and "*" not in host]


def _upload_prefix() -> str:
    media = "/" + settings.MEDIA_URL.strip("/") + "/"
    return media + "uploads/"


def clean_photo_url(value):
    """
    Photo d'un membre de l'équipe ou d'un compte : vide (= pas de photo) ou
    l'adresse d'une image envoyée par l'API de téléversement de la plateforme
    (/media/uploads/…, sur l'un de nos domaines), dans un format d'image courant.
    """
    if value in (None, ""):
        return None
    if not isinstance(value, str):
        raise serializers.ValidationError(PHOTO_NOT_OURS)
    text = value.strip()
    if not text:
        return None

    parsed = urlparse(text)
    if parsed.scheme or parsed.netloc:
        host = (parsed.hostname or "").lower()
        if parsed.scheme not in ("http", "https") or not host:
            raise serializers.ValidationError(PHOTO_NOT_OURS)
        if not validate_host(host, media_hosts()):
            raise serializers.ValidationError(PHOTO_NOT_OURS)
    path = unquote(parsed.path or "")
    normalized = posixpath.normpath(path)
    prefix = _upload_prefix()
    if ".." in path.split("/") or not normalized.startswith(prefix) or parsed.query or parsed.fragment:
        raise serializers.ValidationError(PHOTO_NOT_OURS)

    extension = normalized.rsplit(".", 1)[-1].lower() if "." in normalized.rsplit("/", 1)[-1] else ""
    if extension not in PHOTO_EXTENSIONS:
        raise serializers.ValidationError(PHOTO_BAD_FORMAT)

    relative = normalized[len("/" + settings.MEDIA_URL.strip("/") + "/"):]
    if not default_storage.exists(relative):
        raise serializers.ValidationError(PHOTO_MISSING)
    return text
