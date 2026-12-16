"""
Photos libres (Pexels) pour la couverture d'un cours ou d'un article.

- Recherche : API Pexels (bibliothèque standard, comme payments/feexpay.py),
  locale fr-FR, orientation paysage, 15 par page, délai 10 s. Les résultats
  récents sont gardés en cache par personne pendant 1 h.
- Import : uniquement un identifiant de ces résultats, uniquement en https
  depuis images.pexels.com (redirections comprises), 8 Mo au plus ; la photo
  passe ensuite par la même validation et le même stockage qu'un téléversement.

Mode simulation sans clé Pexels : photos fictives dessinées localement (Pillow).
"""
from __future__ import annotations

import json
import logging
import random
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)

PEXELS_SEARCH_URL = "https://api.pexels.com/v1/search"
PEXELS_IMAGE_HOST = "images.pexels.com"
PER_PAGE = 15
TIMEOUT_SECONDS = 10
DOWNLOAD_TIMEOUT_SECONDS = 20
MAX_DOWNLOAD_BYTES = 8 * 1024 * 1024
RECENT_TTL_SECONDS = 60 * 60
RECENT_MAX = 300

SIMULATION_PHOTOGRAPHER = "Photographe de démonstration"
SIMULATION_PAGES = 3


class PhotoError(Exception):
    """``code`` : PHOTOS_NOT_CONFIGURED, PHOTOS_UNAVAILABLE ou PHOTO_FAILED."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(detail or code)
        self.code = code


def use_simulation() -> bool:
    from .credits import simulation_enabled

    return simulation_enabled() and not settings.PEXELS_API_KEY


def _recent_key(user_id: int) -> str:
    return f"ai-photos-recent:{user_id}"


def remember(user_id: int, photos: list[dict]) -> None:
    """Garde les derniers résultats de la personne (seuls importables)."""
    recent = cache.get(_recent_key(user_id)) or {}
    for photo in photos:
        recent.pop(str(photo["id"]), None)
        recent[str(photo["id"])] = photo
    while len(recent) > RECENT_MAX:
        recent.pop(next(iter(recent)))
    cache.set(_recent_key(user_id), recent, RECENT_TTL_SECONDS)


def recent_photo(user_id: int, photo_id) -> dict | None:
    return (cache.get(_recent_key(user_id)) or {}).get(str(photo_id))


def is_allowed_image_url(url: str) -> bool:
    try:
        parts = urllib.parse.urlsplit(url or "")
    except ValueError:
        return False
    return parts.scheme == "https" and (parts.hostname or "").lower() == PEXELS_IMAGE_HOST and not parts.username


# --------------------------------------------------------------------------- #
# Recherche
# --------------------------------------------------------------------------- #
def _pexels_get(query: str, page: int) -> dict:
    params = urllib.parse.urlencode({
        "query": query, "page": page, "per_page": PER_PAGE,
        "locale": "fr-FR", "orientation": "landscape",
    })
    request = urllib.request.Request(
        f"{PEXELS_SEARCH_URL}?{params}",
        headers={"Authorization": settings.PEXELS_API_KEY, "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as resp:
            body = resp.read(2 * 1024 * 1024)
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            logger.error("Pexels refuse la clé (HTTP %s)", exc.code)
            raise PhotoError("PHOTOS_NOT_CONFIGURED") from None
        logger.warning("Pexels indisponible (HTTP %s)", exc.code)
        raise PhotoError("PHOTOS_UNAVAILABLE") from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        logger.warning("Pexels injoignable (%s)", type(exc).__name__)
        raise PhotoError("PHOTOS_UNAVAILABLE") from None
    try:
        data = json.loads(body or b"{}")
    except ValueError:
        raise PhotoError("PHOTOS_UNAVAILABLE") from None
    return data if isinstance(data, dict) else {}


def search(user_id: int, query: str, page: int, request) -> dict:
    """{"photos": [...], "page", "has_more"} ; les résultats deviennent importables."""
    if use_simulation():
        photos, has_more = _simulated_search(query, page, request)
    else:
        data = _pexels_get(query, page)
        photos = []
        for item in data.get("photos") or []:
            if not isinstance(item, dict) or not isinstance(item.get("src"), dict):
                continue
            src = item["src"]
            download = src.get("large2x") or src.get("large") or src.get("original") or ""
            thumb = src.get("medium") or src.get("small") or ""
            preview = src.get("large") or download
            if not all(is_allowed_image_url(u) for u in (download, thumb, preview)):
                continue
            try:
                photo_id = int(item.get("id"))
            except (TypeError, ValueError):
                continue
            photos.append({
                "id": photo_id,
                "thumb": thumb,
                "preview": preview,
                "width": int(item.get("width") or 0),
                "height": int(item.get("height") or 0),
                "photographer": str(item.get("photographer") or "")[:200],
                "photographer_url": str(item.get("photographer_url") or "")[:500],
                "pexels_url": str(item.get("url") or "")[:500],
                "alt": str(item.get("alt") or "")[:500],
                "_download": download,
            })
        has_more = bool(data.get("next_page"))
    remember(user_id, photos)
    return {
        "photos": [{k: v for k, v in photo.items() if not k.startswith("_")} for photo in photos],
        "page": page,
        "has_more": has_more,
    }


# --------------------------------------------------------------------------- #
# Import
# --------------------------------------------------------------------------- #
class _SameHostRedirects(urllib.request.HTTPRedirectHandler):
    """Une redirection ne peut mener qu'à images.pexels.com, en https."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not is_allowed_image_url(newurl):
            raise PhotoError("PHOTO_FAILED", "redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(url: str) -> bytes:
    if not is_allowed_image_url(url):
        raise PhotoError("PHOTO_FAILED", "host")
    opener = urllib.request.build_opener(_SameHostRedirects)
    request = urllib.request.Request(url, headers={"Accept": "image/jpeg,image/*;q=0.8"})
    try:
        with opener.open(request, timeout=DOWNLOAD_TIMEOUT_SECONDS) as resp:
            if not is_allowed_image_url(resp.geturl()):
                raise PhotoError("PHOTO_FAILED", "host")
            body = resp.read(MAX_DOWNLOAD_BYTES + 1)
    except PhotoError:
        raise
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        logger.warning("Téléchargement Pexels impossible (%s)", type(exc).__name__)
        raise PhotoError("PHOTO_FAILED", "download") from None
    if not body or len(body) > MAX_DOWNLOAD_BYTES:
        raise PhotoError("PHOTO_FAILED", "size")
    return body


def fetch_bytes(photo: dict) -> bytes:
    """Contenu de la photo choisie (fichier local en simulation)."""
    if photo.get("_simulated"):
        return _simulated_file(photo["id"], "preview").read_bytes()
    return download(photo.get("_download") or "")


def credit_line(photo: dict) -> str:
    return f"Photo : {photo.get('photographer') or 'Pexels'} sur Pexels"


# --------------------------------------------------------------------------- #
# Simulation : photos fictives dessinées localement
# --------------------------------------------------------------------------- #
PALETTES = [
    ((250, 196, 112), (214, 108, 58), (92, 64, 51)),     # coucher de soleil
    ((170, 214, 240), (96, 160, 210), (54, 92, 60)),      # ciel et collines
    ((236, 226, 204), (196, 168, 120), (120, 84, 50)),    # sable et terre
    ((210, 232, 214), (120, 180, 130), (40, 90, 60)),     # verdure
    ((232, 214, 240), (150, 120, 190), (60, 50, 90)),     # crépuscule
    ((255, 236, 200), (240, 170, 90), (150, 70, 40)),     # aube
]


def _simulation_dir() -> Path:
    return Path(settings.MEDIA_ROOT) / "ai-simulation"


def _simulated_file(photo_id: int, size: str) -> Path:
    return _simulation_dir() / f"photo-{photo_id}-{size}.jpg"


def _draw(photo_id: int) -> None:
    from PIL import Image, ImageDraw

    rng = random.Random(photo_id)
    top, middle, ground = PALETTES[photo_id % len(PALETTES)]
    width, height = 1200, 800
    image = Image.new("RGB", (width, height), top)
    draw = ImageDraw.Draw(image)
    horizon = int(height * rng.uniform(0.55, 0.7))
    for y in range(horizon):  # ciel en dégradé
        t = y / horizon
        color = tuple(int(top[i] * (1 - t) + middle[i] * t) for i in range(3))
        draw.line([(0, y), (width, y)], fill=color)
    sun_x, sun_y = rng.randint(200, 1000), rng.randint(120, horizon - 120)
    draw.ellipse([sun_x - 70, sun_y - 70, sun_x + 70, sun_y + 70], fill=(255, 244, 214))
    for layer in range(3):  # collines
        shade = tuple(max(0, c - 25 * layer) for c in ground)
        base = horizon + layer * 60
        points = [(0, height)]
        for x in range(0, width + 100, 100):
            points.append((x, base - rng.randint(20, 120)))
        points.append((width, height))
        draw.polygon(points, fill=shade)
    directory = _simulation_dir()
    directory.mkdir(parents=True, exist_ok=True)
    image.save(_simulated_file(photo_id, "preview"), "JPEG", quality=85)
    image.resize((400, 267)).save(_simulated_file(photo_id, "thumb"), "JPEG", quality=80)


def _media_url(request, path: Path) -> str:
    relative = path.relative_to(Path(settings.MEDIA_ROOT)).as_posix()
    media = settings.MEDIA_URL if settings.MEDIA_URL.startswith("/") else "/" + settings.MEDIA_URL
    return request.build_absolute_uri(media + relative)


def _simulated_search(query: str, page: int, request) -> tuple[list[dict], bool]:
    seed = sum(ord(c) for c in query.lower()) % 50
    photos = []
    for index in range(12):
        photo_id = 900000 + seed * 100 + (page - 1) * 12 + index
        if not _simulated_file(photo_id, "thumb").exists():
            _draw(photo_id)
        photos.append({
            "id": photo_id,
            "thumb": _media_url(request, _simulated_file(photo_id, "thumb")),
            "preview": _media_url(request, _simulated_file(photo_id, "preview")),
            "width": 1200,
            "height": 800,
            "photographer": SIMULATION_PHOTOGRAPHER,
            "photographer_url": "https://www.pexels.com",
            "pexels_url": "https://www.pexels.com",
            "alt": f"Photo de démonstration pour « {query[:80]} »",
            "_simulated": True,
        })
    return photos, page < SIMULATION_PAGES


IMAGE_TYPES = (  # premiers octets → extension et type
    (lambda h: h.startswith(b"\xff\xd8\xff"), "jpg", "image/jpeg"),
    (lambda h: h.startswith(b"\x89PNG\r\n\x1a\n"), "png", "image/png"),
    (lambda h: h[:4] == b"RIFF" and h[8:12] == b"WEBP", "webp", "image/webp"),
    (lambda h: h[4:8] == b"ftyp" and b"avif" in h[8:40], "avif", "image/avif"),
)


def as_upload(content: bytes, photo_id):
    """Fichier à téléverser, nommé d'après son vrai format (sinon refusé par l'upload)."""
    from django.core.files.uploadedfile import SimpleUploadedFile

    ext, content_type = "jpg", "image/jpeg"
    for test, ext_found, type_found in IMAGE_TYPES:
        if test(content[:64]):
            ext, content_type = ext_found, type_found
            break
    return SimpleUploadedFile(f"photo-pexels-{photo_id}.{ext}", content, content_type=content_type)
