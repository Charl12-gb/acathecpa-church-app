"""
Models for the `enrollments` app.

Mirrors the FastAPI models:
    - app/models/enrollments.py    -> Enrollment   (composite PK user_id + course_id)
    - app/models/certificate.py    -> Certificate

We keep the same DB table names (`enrollments`, `certificates`) so the
existing schema can be reused / migrated without renaming.
"""
from __future__ import annotations

import uuid
from django.conf import settings
from django.db import models


class Enrollment(models.Model):
    """One row per (user, course) pair."""

    # Django requires a primary key. Since Django doesn't directly support
    # composite primary keys in the ORM, we expose a synthetic auto pk and
    # enforce uniqueness on the (user, course) pair.
    id = models.BigAutoField(primary_key=True)

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="enrollments",
        db_column="user_id",
    )
    course = models.ForeignKey(
        "courses.Course",
        on_delete=models.CASCADE,
        related_name="enrollments",
        db_column="course_id",
    )

    enrolled_at = models.DateTimeField(auto_now_add=True)
    progress_percentage = models.FloatField(default=0.0)
    completed_at = models.DateTimeField(null=True, blank=True)

    completed_lessons = models.JSONField(default=list, blank=True)
    completed_sections = models.JSONField(default=list, blank=True)
    test_attempts = models.JSONField(default=list, blank=True)
    # [{"test_id": 1, "score": 80, "passed": true, "attempted_at": "...",
    #   "questions_summary": [...]}, ...]
    test_scores = models.JSONField(default=list, blank=True)
    # [{"test_id": 1, "score": 80}, ...]

    # Dernière action de l'étudiant (inscription, leçon terminée, quiz commencé
    # ou envoyé, certificat) : « Dernière activité » et tri « Plus récents ».
    last_activity_at = models.DateTimeField(null=True, blank=True)
    # Quiz commencés et pas encore envoyés : le chronomètre part de started_at,
    # même si la page est rechargée. {"<test_id>": {"started_at": "...",
    # "answers": {"<question_id>": ...}, "saved_at": "..."}}
    quizzes_in_progress = models.JSONField(default=dict, blank=True)
    # Tentatives accordées en plus par le formateur : {"<test_id>": 1}
    extra_attempts = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "enrollments"
        constraints = [
            models.UniqueConstraint(
                fields=["user", "course"], name="uq_enrollment_user_course"
            )
        ]
        ordering = ["-enrolled_at"]

    def __str__(self) -> str:  # pragma: no cover
        return f"Enrollment(user={self.user_id}, course={self.course_id})"


def _gen_verification_code() -> str:
    return f"CERT-{uuid.uuid4().hex[:10].upper()}"


class Certificate(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="certificates",
        db_column="user_id",
    )
    course = models.ForeignKey(
        "courses.Course",
        on_delete=models.PROTECT,
        related_name="certificates",
        db_column="course_id",
    )
    issue_date = models.DateTimeField(auto_now_add=True)
    certificate_url = models.CharField(max_length=512, blank=True, null=True)
    verification_code = models.CharField(
        max_length=64, unique=True, blank=True, null=True, db_index=True
    )

    class Meta:
        db_table = "certificates"
        constraints = [
            models.UniqueConstraint(
                fields=["user", "course"], name="uq_user_course_certificate"
            )
        ]
        ordering = ["-issue_date"]

    def __str__(self) -> str:  # pragma: no cover
        return f"Certificate(user={self.user_id}, course={self.course_id})"


DEFAULT_SIGNATORY_TITLE = "Directeur académique"


class CertificateSettings(models.Model):
    """Signataire imprimé sous la signature des certificats (une seule ligne en base).

    Modifiable par l'administration (Paramètres > Certificats) ; s'applique à
    tous les certificats, y compris ceux déjà délivrés, car le PDF est généré
    à la demande.
    """

    signatory_name = models.CharField(max_length=120, blank=True, default="")
    signatory_title = models.CharField(max_length=120, default=DEFAULT_SIGNATORY_TITLE)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        db_table = "certificate_settings"
        verbose_name = "Réglages des certificats"
        verbose_name_plural = "Réglages des certificats"

    def __str__(self) -> str:  # pragma: no cover
        return "Réglages des certificats"

    def save(self, *args, **kwargs):
        self.pk = 1  # une seule ligne
        super().save(*args, **kwargs)

    @classmethod
    def load(cls) -> "CertificateSettings":
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj
