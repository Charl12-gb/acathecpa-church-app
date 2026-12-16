from __future__ import annotations

from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

from apps.accounts.serializers import PublicUserSerializer

from .models import LiveSession, LiveSessionStatus

# A session programmed « now » reaches the server a little later: tolerate it.
PAST_TOLERANCE = timedelta(minutes=5)
PAST_DATE_MESSAGE = "La date et l'heure de la session sont déjà passées : choisissez un moment à venir."

# Durée d'une session : mêmes bornes que les formulaires (création, modification, reprogrammation).
MIN_DURATION_MINUTES = 15
MAX_DURATION_MINUTES = 480
DURATION_MESSAGE = (
    f"La durée doit être comprise entre {MIN_DURATION_MINUTES} et {MAX_DURATION_MINUTES} minutes."
)
COURSE_CHOICE_MESSAGE = "Choisissez une formation, ou « Aucune formation : session ouverte à tous »."


def assert_not_past(value):
    if value < timezone.now() - PAST_TOLERANCE:
        raise serializers.ValidationError({"scheduled_for": PAST_DATE_MESSAGE})


def duration_field():
    return serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=MIN_DURATION_MINUTES,
        max_value=MAX_DURATION_MINUTES,
        error_messages={
            "min_value": DURATION_MESSAGE,
            "max_value": DURATION_MESSAGE,
            "invalid": DURATION_MESSAGE,
        },
    )


class LiveSessionSerializer(serializers.ModelSerializer):
    host_id = serializers.IntegerField(read_only=True)
    course_id = serializers.IntegerField(read_only=True, allow_null=True)
    host_name = serializers.CharField(source="host.name", read_only=True)
    # Nom de la formation (null pour une session ouverte à tous).
    course_title = serializers.SerializerMethodField()
    # Students see the sessions of their courses: only the host's public profile.
    host = PublicUserSerializer(read_only=True)

    def get_course_title(self, obj):
        return obj.course.title if obj.course_id and obj.course else None

    class Meta:
        model = LiveSession
        fields = [
            "id",
            "title",
            "description",
            "scheduled_for",
            "duration_minutes",
            "status",
            "course_id",
            "course_title",
            "open_to_all",
            "host",
            "host_id",
            "host_name",
            "actual_started_at",
            "actual_ended_at",
        ]
        read_only_fields = [
            "id",
            "host",
            "host_id",
            "course_id",
            "course_title",
            "open_to_all",
            "host_name",
            "actual_started_at",
            "actual_ended_at",
        ]


class LiveSessionCreateSerializer(serializers.Serializer):
    # Une formation, ou explicitement aucune (open_to_all) : une session ouverte à
    # tous prévient tous les étudiants, elle ne doit jamais l'être par oubli.
    course_id = serializers.IntegerField(required=False, allow_null=True)
    open_to_all = serializers.BooleanField(required=False, default=False)
    title = serializers.CharField(max_length=255)
    description = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    scheduled_for = serializers.DateTimeField()
    duration_minutes = duration_field()
    status = serializers.ChoiceField(
        choices=LiveSessionStatus.choices,
        required=False,
        default=LiveSessionStatus.SCHEDULED,
    )

    def validate(self, attrs):
        has_course = bool(attrs.get("course_id"))
        if has_course == bool(attrs.get("open_to_all")):
            raise serializers.ValidationError({"course_id": COURSE_CHOICE_MESSAGE})
        if not has_course:
            attrs["course_id"] = None
        if attrs.get("status", LiveSessionStatus.SCHEDULED) == LiveSessionStatus.SCHEDULED:
            assert_not_past(attrs["scheduled_for"])
        return attrs


class LiveSessionUpdateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=255, required=False)
    description = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    scheduled_for = serializers.DateTimeField(required=False)
    duration_minutes = duration_field()
    status = serializers.ChoiceField(choices=LiveSessionStatus.choices, required=False)

    def validate(self, attrs):
        # Moving a scheduled session: the new date must be ahead.
        session = self.context.get("session")
        status = attrs.get("status", getattr(session, "status", LiveSessionStatus.SCHEDULED))
        if "scheduled_for" in attrs and status == LiveSessionStatus.SCHEDULED:
            unchanged = session is not None and attrs["scheduled_for"] == session.scheduled_for
            if not unchanged:
                assert_not_past(attrs["scheduled_for"])
        return attrs


class LiveSessionStatusUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=LiveSessionStatus.choices)


class LiveSessionRescheduleSerializer(serializers.Serializer):
    scheduled_for = serializers.DateTimeField()
    duration_minutes = duration_field()
    title = serializers.CharField(required=False, allow_null=True)
    description = serializers.CharField(required=False, allow_null=True, allow_blank=True)

    def validate_scheduled_for(self, value):
        if value < timezone.now() - PAST_TOLERANCE:
            raise serializers.ValidationError(PAST_DATE_MESSAGE)
        return value


class JitsiJoinResponseSerializer(serializers.Serializer):
    app_id = serializers.CharField()
    domain = serializers.CharField()
    room = serializers.CharField()
    url = serializers.CharField()
    jwt = serializers.CharField(allow_null=True)
    uid = serializers.IntegerField()
