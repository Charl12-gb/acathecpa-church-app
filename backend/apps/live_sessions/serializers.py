from __future__ import annotations

from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

from apps.accounts.serializers import PublicUserSerializer

from .models import LiveSession, LiveSessionStatus

# A session programmed « now » reaches the server a little later: tolerate it.
PAST_TOLERANCE = timedelta(minutes=5)
PAST_DATE_MESSAGE = "La date et l'heure de la session sont déjà passées : choisissez un moment à venir."


def assert_not_past(value):
    if value < timezone.now() - PAST_TOLERANCE:
        raise serializers.ValidationError({"scheduled_for": PAST_DATE_MESSAGE})


class LiveSessionSerializer(serializers.ModelSerializer):
    host_id = serializers.IntegerField(read_only=True)
    course_id = serializers.IntegerField(read_only=True, allow_null=True)
    host_name = serializers.CharField(source="host.name", read_only=True)
    # Students see the sessions of their courses: only the host's public profile.
    host = PublicUserSerializer(read_only=True)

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
            "host",
            "host_id",
            "host_name",
            "actual_started_at",
            "actual_ended_at",
            "meeting_room_name",
        ]
        read_only_fields = [
            "id",
            "host",
            "host_id",
            "course_id",
            "host_name",
            "actual_started_at",
            "actual_ended_at",
            "meeting_room_name",
        ]


class LiveSessionCreateSerializer(serializers.Serializer):
    # Required: without a course no student can see or join the session.
    course_id = serializers.IntegerField()
    title = serializers.CharField(max_length=255)
    description = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    scheduled_for = serializers.DateTimeField()
    duration_minutes = serializers.IntegerField(required=False, allow_null=True)
    status = serializers.ChoiceField(
        choices=LiveSessionStatus.choices,
        required=False,
        default=LiveSessionStatus.SCHEDULED,
    )
    meeting_room_name = serializers.CharField(required=False, allow_null=True)

    def validate(self, attrs):
        if attrs.get("status", LiveSessionStatus.SCHEDULED) == LiveSessionStatus.SCHEDULED:
            assert_not_past(attrs["scheduled_for"])
        return attrs


class LiveSessionUpdateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=255, required=False)
    description = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    scheduled_for = serializers.DateTimeField(required=False)
    duration_minutes = serializers.IntegerField(required=False, allow_null=True)
    status = serializers.ChoiceField(choices=LiveSessionStatus.choices, required=False)
    meeting_room_name = serializers.CharField(required=False, allow_null=True)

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
    duration_minutes = serializers.IntegerField(required=False, allow_null=True)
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
