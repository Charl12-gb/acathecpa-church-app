"""Generic file upload endpoint.

Accepts a multipart/form-data POST with a single ``file`` field (or the raw
file as the body), stores it under MEDIA_ROOT/uploads/<category>/<name> and
returns a JSON ``{"url": "https://…/media/uploads/...", "filename": "...", "size": N, …}``.

The returned URL can then be persisted in the existing CharField columns
(``media_url``, ``video_url``, ``image_url`` …) without any schema change.

``GET /uploads/rules`` gives the accepted formats and sizes per category: the
upload field of every form builds its help text and file filter from it, so
the screens always say exactly what the server accepts.

No SVG, HTML or other markup is ever stored: opened straight from the API's
domain, such a file could run a script (stored XSS). The extension, the type
announced by the browser and the first bytes of the file are all checked.
"""
from __future__ import annotations

import math
import os
import re
import uuid
from pathlib import Path

from django.conf import settings
from django.core.files.storage import default_storage
from rest_framework import status
from rest_framework.parsers import FileUploadParser, FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.permissions.permissions import check_permission


# ─── Accepted formats (the only list: the forms read it from /uploads/rules) ──
# Per category: (name shown to users, extensions).
# No SVG: it may carry a script (SVG files already online stay as they are).
UPLOAD_FORMATS: dict[str, tuple[tuple[str, tuple[str, ...]], ...]] = {
    "image": (
        ("PNG", ("png",)), ("JPG", ("jpg", "jpeg")), ("WebP", ("webp",)),
        ("GIF", ("gif",)), ("AVIF", ("avif",)),
    ),
    "video": (
        ("MP4", ("mp4",)), ("WebM", ("webm",)), ("MOV", ("mov",)),
        ("M4V", ("m4v",)), ("OGG", ("ogg",)), ("AVI", ("avi",)),
    ),
    "audio": (
        ("MP3", ("mp3",)), ("WAV", ("wav",)), ("OGG", ("ogg",)),
        ("M4A", ("m4a",)), ("AAC", ("aac",)), ("FLAC", ("flac",)),
    ),
    "document": (
        ("PDF", ("pdf",)), ("DOC", ("doc",)), ("DOCX", ("docx",)),
        ("PPT", ("ppt",)), ("PPTX", ("pptx",)), ("XLS", ("xls",)),
        ("XLSX", ("xlsx",)), ("TXT", ("txt",)),
    ),
}
ALLOWED_EXTENSIONS = {
    category: {ext for _, exts in formats for ext in exts}
    for category, formats in UPLOAD_FORMATS.items()
}
MAX_SIZE_BYTES_BY_CATEGORY = {
    "image": 10 * 1024 * 1024,        # 10 Mo
    "video": 500 * 1024 * 1024,       # 500 Mo
    "audio": 100 * 1024 * 1024,       # 100 Mo
    "document": 50 * 1024 * 1024,     # 50 Mo
}
# « … pour une image », « … pour une vidéo »…
CATEGORY_LABELS = {
    "image": "une image",
    "video": "une vidéo",
    "audio": "un fichier audio",
    "document": "un document",
}

# Every account may send a picture (its profile photo); videos, sound and
# documents are for whoever may write a course or a post (admins always can).
UPLOAD_PERMISSIONS = ("create_course", "edit_own_course", "create_content", "edit_own_content")
OPEN_CATEGORIES = {"image"}

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9_.-]")

# Types announced by the browser that a page could run (SVG, HTML, XML, script):
# refused whatever the file's name.
MARKUP_CONTENT_TYPES = {
    "image/svg+xml", "text/html", "application/xhtml+xml", "text/xml", "application/xml",
    "text/javascript", "application/javascript", "application/ecmascript", "text/ecmascript",
}
# Start of a markup document once the BOM and blanks are skipped: « < » then a
# letter (any tag: <div, <a, <p, <svg, <style…), « <! » (<!doctype, <!--),
# « <? » (<?xml) or « </ ». No real PDF, sound or video starts that way
# (%PDF-, ID3, RIFF, ftyp, OggS, fLaC…).
_MARKUP_START_RE = re.compile(rb"^<[A-Za-z!?/]")
_TEXT_BOMS = (
    (b"\xef\xbb\xbf", "utf-8"),
    (b"\xff\xfe", "utf-16-le"),
    (b"\xfe\xff", "utf-16-be"),
)
HEAD_BYTES = 1024


def is_raster_image(head: bytes) -> bool:
    """First bytes of a PNG, JPG, GIF, WebP or AVIF picture (whatever its extension says)."""
    return (
        head.startswith(b"\x89PNG\r\n\x1a\n")
        or head.startswith(b"\xff\xd8\xff")
        or head[:6] in (b"GIF87a", b"GIF89a")
        or (head[:4] == b"RIFF" and head[8:12] == b"WEBP")
        or (head[4:8] == b"ftyp" and (b"avif" in head[8:40] or b"avis" in head[8:40]))
    )


def is_markup(head: bytes) -> bool:
    """An HTML, SVG or XML document, whatever the tag (even renamed in .txt, .pdf, .mp3…)."""
    for bom, codec in _TEXT_BOMS:
        if head.startswith(bom):
            head = head[len(bom):].decode(codec, "ignore").encode("utf-8", "ignore")
            break
    return bool(_MARKUP_START_RE.match(head.lstrip()))


def _read_head(upload) -> bytes:
    upload.seek(0)
    head = upload.read(HEAD_BYTES) or b""
    upload.seek(0)
    return head


def format_names(category: str) -> str:
    """« PNG, JPG, WebP, GIF, AVIF »."""
    return ", ".join(name for name, _ in UPLOAD_FORMATS[category])


def human_size(size: int) -> str:
    """Size in French units, never under-stated: 11534336 → « 11 Mo », 1572864 → « 1,5 Mo »."""
    for unit, factor in (("Go", 1024 ** 3), ("Mo", 1024 ** 2), ("Ko", 1024)):
        if size >= factor:
            value = math.ceil(size / factor * 10) / 10  # 10,01 Mo → « 10,1 Mo », not « 10 Mo »
            text = f"{value:.1f}".rstrip("0").rstrip(".")
            return f"{text.replace('.', ',')} {unit}"
    return "1 Ko"


def _detect_category(extension: str) -> str | None:
    ext = extension.lower().lstrip(".")
    for category, exts in ALLOWED_EXTENSIONS.items():
        if ext in exts:
            return category
    return None


def _error(message: str, **extra) -> Response:
    return Response({"detail": message, **extra}, status=status.HTTP_400_BAD_REQUEST)


class RawFileParser(FileUploadParser):
    """
    The file as the raw request body, its name in ``?filename=``.

    Some hosts' firewalls reject every multipart/form-data request (the API
    answers "Error 403.4" before Django sees it); a raw body goes through.
    """

    def get_filename(self, stream, media_type, parser_context):
        request = parser_context.get("request")
        name = request.query_params.get("filename") if request is not None else None
        return name or super().get_filename(stream, media_type, parser_context) or "file"


def can_upload(user, category: str) -> bool:
    if category in OPEN_CATEGORIES or user.is_superuser:
        return True
    return any(check_permission(user, p) for p in UPLOAD_PERMISSIONS)


class UploadRulesView(APIView):
    """``GET /api/v1/uploads/rules`` — accepted formats and maximum size per category."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({
            category: {
                "label": CATEGORY_LABELS[category],
                "formats": format_names(category),
                "extensions": [ext for _, exts in UPLOAD_FORMATS[category] for ext in exts],
                "max_size": MAX_SIZE_BYTES_BY_CATEGORY[category],
                "max_size_label": human_size(MAX_SIZE_BYTES_BY_CATEGORY[category]),
            }
            for category in UPLOAD_FORMATS
        })


class UploadView(APIView):
    """``POST /api/v1/uploads/`` — upload (pictures: everyone; other files: trainers and administration)."""

    # Multipart (classic form) or raw body (?filename=…&category=…).
    parser_classes = [MultiPartParser, FormParser, RawFileParser]
    permission_classes = [IsAuthenticated]

    def post(self, request):
        upload = request.FILES.get("file")
        if upload is None:
            return _error("Aucun fichier reçu. Choisissez un fichier puis réessayez.")

        # Category asked by the form (image/video/audio/document); else guessed from the extension.
        client_category = (
            request.data.get("category") or request.query_params.get("category") or ""
        ).strip().lower() or None
        return save_upload(request, upload, client_category)


def save_upload(request, upload, client_category: str | None = None) -> Response:
    """
    Checks and stores one file (also used by the AI assistant's free photos):
    201 with its URL, or the refusal (400/403) in French.
    """
    original_name = upload.name or "file"
    ext = Path(original_name).suffix.lower().lstrip(".")

    if client_category and client_category not in UPLOAD_FORMATS:
        return _error(
            "Type de fichier demandé inconnu : choisissez une image, une vidéo, "
            "un fichier audio ou un document."
        )
    category = client_category or _detect_category(ext)
    if category is None:
        # Never store a file of an unknown kind (a web page, a program…).
        return _error(
            "Ce type de fichier n'est pas accepté. Envoyez une image, une vidéo, "
            "un fichier audio ou un document (PDF, Word, PowerPoint, Excel ou texte)."
        )

    if not can_upload(request.user, category):
        return Response(
            {"detail": "Vous n'avez pas les droits nécessaires pour téléverser ce type de fichier."},
            status=status.HTTP_403_FORBIDDEN,
        )

    if ext not in ALLOWED_EXTENSIONS[category]:
        return _error(
            f"Ce type de fichier n'est pas accepté pour {CATEGORY_LABELS[category]}. "
            f"Formats acceptés : {format_names(category)}.",
            allowed=sorted(ALLOWED_EXTENSIONS[category]),
        )

    content_type = (upload.content_type or "").split(";")[0].strip().lower()
    if content_type in MARKUP_CONTENT_TYPES:
        return _error(
            f"Ce type de fichier n'est pas accepté pour {CATEGORY_LABELS[category]}. "
            f"Formats acceptés : {format_names(category)}.",
            allowed=sorted(ALLOWED_EXTENSIONS[category]),
        )

    if not upload.size:
        return _error("Ce fichier est vide. Choisissez un autre fichier.")

    max_size = MAX_SIZE_BYTES_BY_CATEGORY[category]
    if upload.size > max_size:
        return _error(
            f"Fichier trop lourd ({human_size(upload.size)}). "
            f"Taille maximale pour {CATEGORY_LABELS[category]} : {human_size(max_size)}."
        )

    # The content itself: a web page or an SVG renamed « photo.png » is refused.
    head = _read_head(upload)
    if category == "image" and not is_raster_image(head):
        return _error(
            "Ce fichier n'est pas une vraie image : son contenu ne correspond à aucun format "
            f"accepté ({format_names(category)}). Choisissez une autre image."
        )
    if is_markup(head):
        return _error(
            "Le contenu de ce fichier n'est pas accepté (page web ou dessin SVG). "
            "Choisissez un autre fichier."
        )

    safe_stem = _SAFE_NAME_RE.sub("_", Path(original_name).stem)[:60] or "file"
    unique = uuid.uuid4().hex[:12]
    final_name = f"{safe_stem}-{unique}.{ext}"
    relative_path = os.path.join("uploads", category, final_name)

    saved_path = default_storage.save(relative_path, upload)
    media_path = settings.MEDIA_URL + saved_path
    if not media_path.startswith("/"):
        media_path = "/" + media_path
    # Toujours renvoyer une URL absolue pour qu'elle soit directement
    # exploitable par <img>/<audio>/<video> sans transformation côté front.
    absolute_url = request.build_absolute_uri(media_path)

    return Response(
        {
            "url": absolute_url,
            "filename": final_name,
            "original_name": original_name,
            "size": upload.size,
            "content_type": upload.content_type,
            "category": category,
        },
        status=status.HTTP_201_CREATED,
    )
