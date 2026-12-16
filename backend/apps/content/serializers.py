from __future__ import annotations

from pathlib import PurePosixPath
from urllib.parse import urlparse

from django.conf import settings
from django.http.request import split_domain_port, validate_host
from rest_framework import serializers

from apps.accounts.serializers import PublicUserSerializer
from apps.courses.serializers import SECTION_VIDEO_URL_HELP, UPLOADED_MEDIA_PREFIX, video_url_error
from apps.uploads.views import ALLOWED_EXTENSIONS, format_names

from .models import Content, ContentFormat


class ContentSerializer(serializers.ModelSerializer):
    author_id = serializers.IntegerField(read_only=True)
    author_name = serializers.CharField(source="author.name", read_only=True)
    author = PublicUserSerializer(read_only=True)

    class Meta:
        model = Content
        fields = [
            "id",
            "title",
            "description",
            "content_body",
            "type",
            "format",
            "media_url",
            "cover_url",
            "is_premium",
            "price",
            "status",
            "tags",
            "author",
            "author_id",
            "author_name",
            "created_at",
            "updated_at",
            "published_at",
        ]
        read_only_fields = ["id", "author", "author_id", "author_name", "created_at", "updated_at", "published_at"]


DESCRIPTION_MAX_LENGTH = 300

# --------------------------------------------------------------------------- #
# Media and cover links. The public page puts media_url in an <iframe> (PDF,
# video), an <audio> player or a link: never a "javascript:" or "data:" link,
# never a page of another site.
# --------------------------------------------------------------------------- #
MEDIA_LINK_INVALID = "Lien du fichier invalide : envoyez le fichier depuis l'éditeur."
PDF_FILE_NEEDED = "Pour un contenu au format PDF, envoyez un fichier PDF."
AUDIO_FILE_NEEDED = f"Pour un contenu audio, envoyez un fichier audio ({format_names('audio')})."
VIDEO_FILE_NEEDED = (
    f"Pour un contenu vidéo, envoyez un fichier vidéo ({format_names('video')}) "
    "ou indiquez le lien d'une vidéo YouTube ou Vimeo."
)
COVER_INVALID = "Image de couverture invalide : envoyez une image depuis l'éditeur."


def _is_web_link(value: str) -> bool:
    """An absolute http(s) link, or the path of a file uploaded here (/media/uploads/…)."""
    if value.startswith(UPLOADED_MEDIA_PREFIX):
        return True
    parsed = urlparse(value)
    return parsed.scheme in ("http", "https") and bool(parsed.hostname)


def _is_uploaded_file(value: str, extensions: set[str], request=None) -> bool:
    """A file uploaded on the platform (/media/uploads/…) with one of ``extensions``."""
    parsed = urlparse(value)
    if parsed.scheme or parsed.netloc:
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            return False
        host = parsed.hostname.lower()
        own_host = split_domain_port(request.get_host())[0] if request is not None else None
        if host != own_host and not validate_host(host, settings.ALLOWED_HOSTS):
            return False
    path = parsed.path or ""
    if not path.startswith(UPLOADED_MEDIA_PREFIX) or ".." in path.split("/"):
        return False
    return PurePosixPath(path).suffix.lower().lstrip(".") in extensions


def media_url_error(media_url: str, fmt: str | None, request=None) -> str | None:
    """French error message if ``media_url`` does not suit the content's format, else None."""
    if fmt == ContentFormat.PDF:
        return None if _is_uploaded_file(media_url, {"pdf"}, request) else PDF_FILE_NEEDED
    if fmt == ContentFormat.AUDIO:
        return None if _is_uploaded_file(media_url, ALLOWED_EXTENSIONS["audio"], request) else AUDIO_FILE_NEEDED
    if fmt == ContentFormat.VIDEO:
        if _is_uploaded_file(media_url, ALLOWED_EXTENSIONS["video"], request):
            return None
        if urlparse(media_url).path.startswith(UPLOADED_MEDIA_PREFIX):
            return VIDEO_FILE_NEEDED  # a file sent here, but not a video
        return video_url_error(media_url, request, SECTION_VIDEO_URL_HELP)
    return None if _is_web_link(media_url) else MEDIA_LINK_INVALID


class ContentWriteSerializer(serializers.ModelSerializer):
    # Short summary shown on the cards and under the title of the public page.
    description = serializers.CharField(
        required=False, allow_blank=True, allow_null=True, max_length=DESCRIPTION_MAX_LENGTH,
        error_messages={"max_length": f"La description ne doit pas dépasser {DESCRIPTION_MAX_LENGTH} caractères."},
    )

    class Meta:
        model = Content
        fields = [
            "title",
            "description",
            "content_body",
            "type",
            "format",
            "media_url",
            "cover_url",
            "is_premium",
            "price",
            "status",
            "tags",
        ]

    def validate_cover_url(self, value):
        # Sent by the editor's image upload: a picture uploaded here.
        value = (value or "").strip() or None
        if value and not _is_uploaded_file(value, ALLOWED_EXTENSIONS["image"], self.context.get("request")):
            raise serializers.ValidationError(COVER_INVALID)
        return value

    def validate(self, attrs):
        attrs = super().validate(attrs)
        # The public page shows the media in a player, a frame or a link: the
        # file must suit the format (a PDF for "PDF"…) and come from here, or be
        # a YouTube / Vimeo video.
        if "format" in attrs or "media_url" in attrs:
            fmt = attrs.get("format", getattr(self.instance, "format", None))
            media_url = (attrs.get("media_url", getattr(self.instance, "media_url", None)) or "").strip()
            if "media_url" in attrs:
                attrs["media_url"] = media_url or None
            if media_url:
                error = media_url_error(media_url, fmt, self.context.get("request"))
                if error:
                    raise serializers.ValidationError({"media_url": error})
        # Premium means paid: a premium content needs a real price.
        if self.instance is None or "price" in attrs or "is_premium" in attrs:
            is_premium = attrs.get("is_premium", getattr(self.instance, "is_premium", False))
            price = attrs.get("price", getattr(self.instance, "price", None))
            if price is not None and price < 0:
                raise serializers.ValidationError({"price": "Le prix ne peut pas être négatif."})
            if is_premium and not price:
                raise serializers.ValidationError({
                    "price": "Indiquez un prix supérieur à 0 pour un contenu premium, ou décochez « Contenu premium ».",
                })
            if not is_premium and "price" in attrs:
                attrs["price"] = None
        return attrs
