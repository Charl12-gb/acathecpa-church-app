"""Documentation fonctionnelle, protégée par un code d'accès.

Le texte (un fichier Markdown par chapitre, dans contenu/) et les captures
(captures/) ne sont servis qu'avec un laissez-passer obtenu en donnant le code.
Ces deux dossiers sont hors du dépôt (public) : scripts/deploy.sh les envoie.
Le code se règle dans le .env (DOCUMENTATION_ACCESS_CODE) : jamais dans le dépôt.
Sans code réglé, la documentation reste fermée.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import time
from pathlib import Path
from typing import Optional

from django.conf import settings
from django.core import signing
from django.core.cache import cache

BASE_DIR = Path(__file__).resolve().parent
CONTENT_DIR = BASE_DIR / "contenu"
CAPTURES_DIR = BASE_DIR / "captures"

# Laissez-passer valable 12 heures : le temps de lire sans retaper le code.
PASS_MAX_AGE_SECONDS = 12 * 60 * 60
_SALT = "documentation-access"

# Contre les essais au hasard : 10 codes faux par adresse et par quart d'heure.
FAILED_WINDOW_SECONDS = 15 * 60
FAILED_MAX_PER_IP = 10

_CAPTURE_NAME = re.compile(r"^[0-9]{2}-[a-z0-9-]+\.(jpg|jpeg|png|webp)$")
_CONTENT_TYPES = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}


def _code() -> str:
    return (getattr(settings, "DOCUMENTATION_ACCESS_CODE", "") or "").strip()


def is_open() -> bool:
    return bool(_code())


def _normalize(code: str) -> bytes:
    # Majuscules ou minuscules, espaces autour : même code.
    return (code or "").strip().upper().encode()


def code_is_valid(code: str) -> bool:
    return is_open() and hmac.compare_digest(_normalize(code), _normalize(_code()))


def _fingerprint() -> str:
    # Changer le code dans le .env annule les laissez-passer déjà donnés.
    return hashlib.sha256(_normalize(_code())).hexdigest()[:20]


def issue_pass() -> str:
    return signing.TimestampSigner(salt=_SALT).sign(_fingerprint())


def pass_is_valid(token: Optional[str]) -> bool:
    if not token or not is_open():
        return False
    try:
        value = signing.TimestampSigner(salt=_SALT).unsign(token, max_age=PASS_MAX_AGE_SECONDS)
    except signing.BadSignature:  # SignatureExpired en fait partie
        return False
    return hmac.compare_digest(value, _fingerprint())


# --------------------------------------------------------------------------- #
# Essais
# --------------------------------------------------------------------------- #
def _failed_key(ip: str) -> str:
    return f"documentation-fail:{ip}"


def retry_after(ip: str) -> int:
    """Secondes à attendre avant un nouvel essai (0 : essai permis)."""
    if cache.get(_failed_key(ip), 0) < FAILED_MAX_PER_IP:
        return 0
    started = cache.get(_failed_key(ip) + ":start") or time.time()
    return max(1, int(started + FAILED_WINDOW_SECONDS - time.time()))


def record_failure(ip: str) -> None:
    key = _failed_key(ip)
    if cache.add(key, 1, FAILED_WINDOW_SECONDS):
        cache.set(key + ":start", time.time(), FAILED_WINDOW_SECONDS)
        return
    try:
        cache.incr(key)
    except ValueError:
        cache.set(key, 1, FAILED_WINDOW_SECONDS)
        cache.set(key + ":start", time.time(), FAILED_WINDOW_SECONDS)


# --------------------------------------------------------------------------- #
# Contenu
# --------------------------------------------------------------------------- #
def chapters() -> list[dict]:
    """Les chapitres dans l'ordre de leur numéro : « 04-espace-etudiant.md »."""
    out = []
    for path in sorted(CONTENT_DIR.glob("[0-9][0-9]-*.md")):
        text = path.read_text(encoding="utf-8")
        first = next((line for line in text.splitlines() if line.strip()), "")
        title = first[2:].strip() if first.startswith("# ") else path.stem
        out.append({"slug": path.stem, "title": title, "markdown": text})
    return out


def last_update() -> Optional[float]:
    files = list(CONTENT_DIR.glob("*.md")) + list(CAPTURES_DIR.glob("*"))
    return max((f.stat().st_mtime for f in files), default=None)


_SIZES: dict[tuple[str, float], tuple[int, int]] = {}


def capture_sizes() -> dict[str, list[int]]:
    """Largeur et hauteur de chaque capture : la page réserve leur place avant
    leur chargement (sinon le texte bouge et un lien vers une section tombe à côté)."""
    from PIL import Image  # lecture de l'en-tête seulement

    sizes: dict[str, list[int]] = {}
    if not CAPTURES_DIR.is_dir():
        return sizes
    for path in CAPTURES_DIR.iterdir():
        if not _CAPTURE_NAME.match(path.name):
            continue
        key = (path.name, path.stat().st_mtime)
        if key not in _SIZES:
            try:
                with Image.open(path) as img:
                    _SIZES[key] = img.size
            except OSError:
                continue
        sizes[path.name] = list(_SIZES[key])
    return sizes


def capture(name: str) -> Optional[tuple[Path, str]]:
    """Le fichier d'une capture et son type, ou None (nom refusé ou fichier absent)."""
    if not _CAPTURE_NAME.match(name or ""):
        return None
    path = CAPTURES_DIR / name
    if not path.is_file():
        return None
    return path, _CONTENT_TYPES[name.rsplit(".", 1)[1]]
