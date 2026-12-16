from rest_framework import serializers


class StudentDashboardStatsSerializer(serializers.Serializer):
    enrolled_courses_count = serializers.IntegerField()
    certificates_count = serializers.IntegerField()
    completed_lessons_count = serializers.IntegerField()
    total_lessons_count = serializers.IntegerField()
    # Durée des leçons terminées, d'après la durée indiquée par le formateur.
    study_minutes = serializers.IntegerField()
    total_study_hours = serializers.FloatField()
    average_progress = serializers.FloatField()


class EnrolledCourseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    title = serializers.CharField()
    progress = serializers.FloatField()
    completed = serializers.BooleanField()
    last_activity_timestamp = serializers.CharField(allow_null=True)
    image_url = serializers.CharField(allow_null=True)


class OverallProgressSerializer(serializers.Serializer):
    completed_percentage = serializers.FloatField()
    in_progress_percentage = serializers.FloatField()


class WeeklyActivitySerializer(serializers.Serializer):
    day_of_week = serializers.CharField()
    date = serializers.CharField()
    # Inscriptions, cours terminés et quiz passés ce jour-là.
    activities = serializers.IntegerField()


class RecommendedCourseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    title = serializers.CharField()
    category = serializers.CharField(allow_null=True)
    instructor_name = serializers.CharField()
    lessons_count = serializers.IntegerField()
    # Somme des durées des leçons (None si aucune durée n'est indiquée).
    duration_minutes = serializers.IntegerField(allow_null=True)
    image_url = serializers.CharField(allow_null=True)


class RecentCertificateSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    course_name = serializers.CharField()
    date_obtained = serializers.CharField(allow_null=True)
