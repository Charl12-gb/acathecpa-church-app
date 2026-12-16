from __future__ import annotations

from django.conf import settings
from rest_framework import serializers

from .certificate_pdf import holder_name, verification_url
from .models import Certificate, CertificateSettings, Enrollment


# --------------------------------------------------------------------------- #
# Test attempts (nested in Enrollment)
# --------------------------------------------------------------------------- #
class TestAnswerSerializer(serializers.Serializer):
    question_id = serializers.IntegerField()
    # Option text, or option index (0-based).
    answer = serializers.JSONField(required=False, allow_null=True)


class TestAttemptInputSerializer(serializers.Serializer):
    """Payload sent by the frontend: only the answers. Grading is server-side."""

    answers = TestAnswerSerializer(many=True)


# --------------------------------------------------------------------------- #
# Enrollment / Progress
# --------------------------------------------------------------------------- #
class EnrollmentProgressSerializer(serializers.ModelSerializer):
    user_id = serializers.IntegerField(read_only=True)
    course_id = serializers.IntegerField(read_only=True)
    # Quiz commencés et pas encore envoyés, avec l'heure de fin s'ils sont minutés.
    quizzes_in_progress = serializers.SerializerMethodField()
    # Désinscription possible : formation gratuite et aucun quiz passé ou commencé.
    can_unenroll = serializers.SerializerMethodField()

    class Meta:
        model = Enrollment
        fields = [
            "user_id",
            "course_id",
            "enrolled_at",
            "completed_at",
            "last_activity_at",
            "progress_percentage",
            "completed_lessons",
            "completed_sections",
            "test_attempts",
            "test_scores",
            "quizzes_in_progress",
            "extra_attempts",
            "can_unenroll",
        ]
        read_only_fields = fields

    def get_can_unenroll(self, obj) -> bool:
        from .services import unenroll_blocker

        return unenroll_blocker(obj) is None

    def get_quizzes_in_progress(self, obj) -> dict:
        from apps.courses.models import CourseTest

        from .services import quiz_state

        pending = obj.quizzes_in_progress or {}
        ids = [int(k) for k in pending if str(k).isdigit()]
        if not ids:
            return {}
        out = {}
        for test in CourseTest.objects.filter(pk__in=ids, section__course_id=obj.course_id):
            state = quiz_state(obj, test)
            out[str(test.id)] = {
                "started_at": state["started_at"],
                "deadline": state["deadline"],
                "remaining_seconds": state["remaining_seconds"],
                "answers": state["answers"],
            }
        return out


class EnrollmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Enrollment
        fields = [
            "id",
            "user",
            "course",
            "enrolled_at",
            "progress_percentage",
            "completed_at",
        ]
        read_only_fields = fields


# --------------------------------------------------------------------------- #
# Certificates
# --------------------------------------------------------------------------- #
class CertificateSerializer(serializers.ModelSerializer):
    user_id = serializers.IntegerField(read_only=True)
    course_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = Certificate
        fields = [
            "id",
            "user",
            "user_id",
            "course",
            "course_id",
            "issue_date",
            "certificate_url",
            "verification_code",
        ]
        read_only_fields = fields


class CertificateDisplaySerializer(serializers.ModelSerializer):
    course_title = serializers.CharField(source="course.title", read_only=True)
    course_image_url = serializers.CharField(source="course.image_url", read_only=True, allow_null=True)
    holder_name = serializers.SerializerMethodField()
    verification_url = serializers.SerializerMethodField()
    institution = serializers.SerializerMethodField()
    signatory_name = serializers.SerializerMethodField()
    signatory_title = serializers.SerializerMethodField()

    class Meta:
        model = Certificate
        fields = [
            "id",
            "course_id",
            "course_title",
            "course_image_url",
            "issue_date",
            "certificate_url",
            "verification_code",
            "holder_name",
            "verification_url",
            "institution",
            "signatory_name",
            "signatory_title",
        ]
        read_only_fields = fields

    def get_holder_name(self, obj) -> str:
        return holder_name(obj.user)

    def get_verification_url(self, obj) -> str:
        return verification_url(obj.verification_code)

    def get_institution(self, obj) -> str:
        return settings.PROJECT_NAME

    def _signatory(self) -> CertificateSettings:
        # Lu une seule fois par réponse, même pour une liste de certificats.
        if not hasattr(self, "_signatory_settings"):
            self._signatory_settings = CertificateSettings.load()
        return self._signatory_settings

    def get_signatory_name(self, obj) -> str:
        return self._signatory().signatory_name

    def get_signatory_title(self, obj) -> str:
        return self._signatory().signatory_title


class CertificateVerificationSerializer(serializers.ModelSerializer):
    holder_name = serializers.SerializerMethodField()
    course_title = serializers.CharField(source="course.title", read_only=True)
    valid = serializers.SerializerMethodField()

    class Meta:
        model = Certificate
        fields = ["verification_code", "holder_name", "course_title", "issue_date", "valid"]
        read_only_fields = fields

    def get_holder_name(self, obj) -> str:
        return obj.user.name or obj.user.email.split("@")[0]

    def get_valid(self, obj) -> bool:
        return True


class CertificateSettingsSerializer(serializers.ModelSerializer):
    """Paramètres > Certificats (administration)."""

    # Les espaces en début et en fin sont retirés (comportement par défaut de CharField).
    signatory_name = serializers.CharField(
        max_length=120, allow_blank=True, required=False,
        error_messages={"max_length": "120 caractères au maximum."},
    )
    signatory_title = serializers.CharField(
        max_length=120,
        error_messages={
            "blank": "Indiquez la fonction du signataire.",
            "required": "Indiquez la fonction du signataire.",
            "max_length": "120 caractères au maximum.",
        },
    )
    updated_by_name = serializers.SerializerMethodField()

    class Meta:
        model = CertificateSettings
        fields = ["signatory_name", "signatory_title", "updated_at", "updated_by_name"]
        read_only_fields = ["updated_at", "updated_by_name"]

    def get_updated_by_name(self, obj) -> str | None:
        user = obj.updated_by
        return (user.name or user.email) if user else None
