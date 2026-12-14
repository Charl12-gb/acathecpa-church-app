"""Validation of the social links shown on public profiles (team, professors)."""
from __future__ import annotations

from urllib.parse import urlparse

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import EmailValidator, URLValidator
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
