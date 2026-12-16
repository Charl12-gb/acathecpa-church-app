"""Serializers for the professors module + admin/professor dashboards."""
from __future__ import annotations

from rest_framework import serializers

from apps.accounts.models import ProfessorProfile, User
from apps.accounts.serializers import (
    ProfessorProfileSerializer,
    UserSerializer,
    clean_name,
    clean_password,
    clean_phone,
)
from apps.team.validators import clean_photo_url, clean_social_links

NAME_REQUIRED = "Le nom du professeur est requis."
SPECIALIZATION_REQUIRED = "La spécialisation est requise."


class _SocialLinksMixin:
    def validate_social_links(self, value):
        return clean_social_links(value)


# --------------------------------------------------------------------------- #
# Profile create/update payloads
# --------------------------------------------------------------------------- #
class ProfessorProfileCreateForExistingUserSerializer(_SocialLinksMixin, serializers.ModelSerializer):
    specialization = serializers.CharField(
        min_length=1, error_messages={"blank": SPECIALIZATION_REQUIRED, "required": SPECIALIZATION_REQUIRED}
    )

    class Meta:
        model = ProfessorProfile
        fields = (
            "specialization", "bio", "education", "experience", "skills", "social_links",
        )


class ProfessorProfileUpdateSerializer(_SocialLinksMixin, serializers.ModelSerializer):
    class Meta:
        model = ProfessorProfile
        fields = (
            "specialization", "bio", "education", "experience", "skills", "social_links",
        )
        extra_kwargs = {f: {"required": False} for f in fields}


class ProfessorUserAndProfileCreateSerializer(_SocialLinksMixin, serializers.Serializer):
    """
    Flat payload to create both a `User` (with role=professor) and a
    `ProfessorProfile`. Mirrors FastAPI's `ProfessorUserAndProfileCreate`.
    """
    # User fields
    email = serializers.EmailField()
    # Facultatif : sans mot de passe, le professeur reçoit une invitation pour le choisir.
    password = serializers.CharField(min_length=8, write_only=True, required=False, allow_blank=True)
    # Without a name the professor would show up as "N/A" everywhere.
    name = serializers.CharField(
        max_length=255, error_messages={"blank": NAME_REQUIRED, "required": NAME_REQUIRED, "null": NAME_REQUIRED}
    )
    phone = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    country = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    birthdate = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    # Photo du compte (adresse renvoyée par /uploads/), facultative.
    avatar_url = serializers.CharField(required=False, allow_null=True, allow_blank=True, max_length=512)

    # Profile fields
    specialization = serializers.CharField(
        min_length=1, error_messages={"blank": SPECIALIZATION_REQUIRED, "required": SPECIALIZATION_REQUIRED}
    )
    bio = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    education = serializers.JSONField(required=False)
    experience = serializers.JSONField(required=False)
    skills = serializers.JSONField(required=False)
    social_links = serializers.JSONField(required=False)

    # Same rules as the accounts forms: no HTML in a name, an international phone
    # number (normalised to "+229…") that no other account uses.
    def validate_name(self, value):
        value = clean_name(value)
        if not value:
            raise serializers.ValidationError(NAME_REQUIRED)
        return value

    def validate_phone(self, value):
        return clean_phone(value)

    def validate_avatar_url(self, value):
        return clean_photo_url(value)

    def validate(self, attrs):
        password = attrs.get("password")
        if password:
            candidate = User(email=attrs.get("email") or "", name=attrs.get("name") or "")
            try:
                clean_password(password, user=candidate)
            except serializers.ValidationError as exc:
                raise serializers.ValidationError({"password": exc.detail})
        return attrs


# --------------------------------------------------------------------------- #
# Admin dashboard
# --------------------------------------------------------------------------- #
class AdminDashboardStatsSerializer(serializers.Serializer):
    total_users = serializers.IntegerField()
    total_professors = serializers.IntegerField()
    total_courses = serializers.IntegerField()
    new_enrollments_last_month = serializers.IntegerField()


class ProfessorStatsSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    email = serializers.CharField()
    courses_count = serializers.IntegerField()
    published_courses_count = serializers.IntegerField()
    students_count = serializers.IntegerField()
    active_students_count = serializers.IntegerField()
    average_rating = serializers.FloatField()
    specialization = serializers.CharField(allow_null=True)
    phone = serializers.CharField(allow_null=True)
    is_active = serializers.BooleanField()
    latest_course_published_at = serializers.CharField(allow_null=True)


class RecentActivitySerializer(serializers.Serializer):
    id = serializers.CharField()
    user_name = serializers.CharField()
    action = serializers.CharField()
    resource_name = serializers.CharField()
    timestamp = serializers.CharField()


class UserDistributionSerializer(serializers.Serializer):
    students_count = serializers.IntegerField()
    professors_count = serializers.IntegerField()
    admins_count = serializers.IntegerField()


class MonthlyRegistrationSerializer(serializers.Serializer):
    month = serializers.CharField()  # French short label: "août", "déc."…
    month_start = serializers.CharField()  # ISO date of the 1st of the month
    count = serializers.IntegerField()


# --------------------------------------------------------------------------- #
# Professor dashboard
# --------------------------------------------------------------------------- #
class ProfessorDashboardStatsSerializer(serializers.Serializer):
    published_courses_count = serializers.IntegerField()
    total_students_count = serializers.IntegerField()
    certificates_count = serializers.IntegerField()
    revenue = serializers.FloatField()
    total_questions_count = serializers.IntegerField()


class CoursePerformanceSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    title = serializers.CharField()
    students_count = serializers.IntegerField()
    average_progress = serializers.FloatField()
    last_updated = serializers.CharField()


class StudentEngagementSerializer(serializers.Serializer):
    course_name = serializers.CharField()
    average_progress = serializers.FloatField()


class StudentDistributionInProfessorCoursesSerializer(serializers.Serializer):
    active_students_count = serializers.IntegerField()
    inactive_students_count = serializers.IntegerField()
    completed_students_count = serializers.IntegerField()


class ProfessorRecentActivitySerializer(serializers.Serializer):
    id = serializers.CharField()
    student_name = serializers.CharField()
    course_name = serializers.CharField()
    activity_type = serializers.CharField()
    content = serializers.CharField()
    timestamp = serializers.CharField()


__all__ = [
    "ProfessorProfileCreateForExistingUserSerializer",
    "ProfessorProfileUpdateSerializer",
    "ProfessorUserAndProfileCreateSerializer",
    "AdminDashboardStatsSerializer",
    "ProfessorStatsSerializer",
    "RecentActivitySerializer",
    "UserDistributionSerializer",
    "MonthlyRegistrationSerializer",
    "ProfessorDashboardStatsSerializer",
    "CoursePerformanceSerializer",
    "StudentEngagementSerializer",
    "StudentDistributionInProfessorCoursesSerializer",
    "ProfessorRecentActivitySerializer",
    "UserSerializer",
    "ProfessorProfileSerializer",
]
