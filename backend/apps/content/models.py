"""
Models for the `content` app (articles + podcasts).

Mirrors `backend/app/models/content.py` (FastAPI). Uses lowercase enum values
to remain compatible with existing data.
"""
from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone


class ContentType(models.TextChoices):
    ARTICLE = "article", "Article"
    PODCAST = "podcast", "Podcast"


class ContentFormat(models.TextChoices):
    AUDIO = "audio", "Audio"
    VIDEO = "video", "Vidéo"
    TEXT = "text", "Texte"
    PDF = "pdf", "PDF"


class ContentStatus(models.TextChoices):
    DRAFT = "draft", "Brouillon"
    PUBLISHED = "published", "Publié"


class Content(models.Model):
    id = models.BigAutoField(primary_key=True)
    title = models.CharField(max_length=255, db_index=True)
    description = models.TextField(blank=True, null=True)
    content_body = models.TextField(blank=True, null=True)
    type = models.CharField(max_length=16, choices=ContentType.choices)
    format = models.CharField(
        max_length=16, choices=ContentFormat.choices, blank=True, null=True
    )
    media_url = models.CharField(max_length=512, blank=True, null=True)
    # Image shown on the cards and at the top of the public page (uploaded file).
    cover_url = models.CharField(max_length=512, blank=True, null=True)
    is_premium = models.BooleanField(default=False)
    price = models.FloatField(blank=True, null=True)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="authored_content",
        db_column="author_id",
    )
    status = models.CharField(
        max_length=16, choices=ContentStatus.choices, default=ContentStatus.DRAFT
    )
    tags = models.JSONField(blank=True, null=True, default=list)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    # First time the post went public: the date shown to readers and the order
    # of the public lists. Kept if the post is moved back to draft and republished.
    published_at = models.DateTimeField(blank=True, null=True, db_index=True)

    class Meta:
        db_table = "contents"
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if self.status == ContentStatus.PUBLISHED and self.published_at is None:
            self.published_at = timezone.now()
            update_fields = kwargs.get("update_fields")
            if update_fields is not None:
                kwargs["update_fields"] = {*update_fields, "published_at"}
        super().save(*args, **kwargs)

    def __str__(self) -> str:  # pragma: no cover
        return f"Content(id={self.id}, title={self.title!r})"
