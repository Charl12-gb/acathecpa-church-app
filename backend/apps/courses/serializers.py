from urllib.parse import parse_qs, urlparse

from django.conf import settings
from django.http.request import split_domain_port, validate_host
from rest_framework import serializers

from apps.accounts.serializers import PublicUserSerializer

from .models import (
    Category,
    Course,
    CourseLesson,
    CourseSection,
    CourseSectionType,
    CourseTest,
    LessonType,
    TestQuestion,
)


# --------------------------------------------------------------------------- #
# Video links (lessons and sections)
# --------------------------------------------------------------------------- #
# A lesson video is played in an <iframe> on the student side: only accept
# absolute links to YouTube, Vimeo or a file uploaded on the platform itself.
UPLOADED_MEDIA_PREFIX = "/media/uploads/"
# Lessons only take a link in the editor; a section's video may be uploaded.
VIDEO_URL_HELP = (
    "Indiquez le lien complet d'une vidéo YouTube ou Vimeo "
    "(ex. https://www.youtube.com/watch?v=…)."
)
SECTION_VIDEO_URL_HELP = (
    "Téléversez la vidéo, ou indiquez le lien complet d'une vidéo YouTube ou Vimeo "
    "(ex. https://www.youtube.com/watch?v=…)."
)


def _host_in(host: str, domains: tuple[str, ...]) -> bool:
    return any(host == d or host.endswith("." + d) for d in domains)


def _is_platform_host(host: str, request=None) -> bool:
    if request is not None:
        own_host, _ = split_domain_port(request.get_host())
        if host == own_host:
            return True
    return validate_host(host, settings.ALLOWED_HOSTS)


def video_url_error(url: str, request=None, help_text: str = VIDEO_URL_HELP) -> str | None:
    """French error message if `url` is not an accepted video link, else None."""
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in ("http", "https") or not host:
        return help_text
    path = parsed.path or ""
    segments = [s for s in path.split("/") if s]
    if _host_in(host, ("youtube.com", "youtube-nocookie.com")):
        if path == "/watch" and parse_qs(parsed.query).get("v", [""])[0]:
            return None
        if len(segments) >= 2 and segments[0] in ("embed", "shorts", "live", "v"):
            return None
        return "Ce lien YouTube ne mène pas à une vidéo. " + help_text
    if host == "youtu.be":
        return None if segments else "Ce lien YouTube ne mène pas à une vidéo. " + help_text
    if _host_in(host, ("vimeo.com",)):
        if any(s.isdigit() for s in segments):
            return None
        return "Ce lien Vimeo ne mène pas à une vidéo. " + help_text
    if path.startswith(UPLOADED_MEDIA_PREFIX) and _is_platform_host(host, request):
        return None
    if help_text == VIDEO_URL_HELP:
        return "Seules les vidéos YouTube ou Vimeo sont acceptées. " + help_text
    return "Seules les vidéos YouTube, Vimeo ou téléversées sur la plateforme sont acceptées."


# --------------------------------------------------------------------------- #
# Titles: plain text only (defence in depth against HTML injection)
# --------------------------------------------------------------------------- #
TITLE_HTML_MESSAGE = "Le titre ne peut pas contenir les caractères < ou >."


class PlainTitleMixin:
    """`title` is shown on pages, emails and certificates: no `<` or `>`."""

    def validate_title(self, value):
        if value and ("<" in value or ">" in value):
            raise serializers.ValidationError(TITLE_HTML_MESSAGE)
        return value


class VideoUrlMixin:
    """`video_url` must be empty or an accepted video link (see video_url_error)."""

    video_url_help = VIDEO_URL_HELP

    def validate_video_url(self, value):
        if value is None or not str(value).strip():
            return None
        value = str(value).strip()
        request = self.context.get("request")
        # Older uploads were stored as a path: make it absolute, so the player
        # never resolves it against the front-end's own address.
        if request is not None and value.startswith(UPLOADED_MEDIA_PREFIX):
            value = request.build_absolute_uri(value)
        error = video_url_error(value, request, self.video_url_help)
        if error:
            raise serializers.ValidationError(error)
        return value


# --------------------------------------------------------------------------- #
# Category
# --------------------------------------------------------------------------- #
class CategorySerializer(serializers.ModelSerializer):
    name = serializers.CharField(
        max_length=128,
        error_messages={
            "blank": "Indiquez le nom de la catégorie.",
            "required": "Indiquez le nom de la catégorie.",
            "max_length": "Le nom de la catégorie ne doit pas dépasser 128 caractères.",
        },
    )

    class Meta:
        model = Category
        fields = ("id", "name", "description", "is_active", "created_at")
        read_only_fields = ("id", "created_at")

    def validate_name(self, value):
        value = " ".join(value.split())
        if not value:
            raise serializers.ValidationError("Indiquez le nom de la catégorie.")
        if "<" in value or ">" in value:
            raise serializers.ValidationError("Le nom ne peut pas contenir les caractères < ou >.")
        # « Théologie » and « théologie » are the same category.
        same = Category.objects.filter(name__iexact=value)
        if self.instance is not None:
            same = same.exclude(pk=self.instance.pk)
        if same.exists():
            raise serializers.ValidationError("Une catégorie porte déjà ce nom.")
        return value


# --------------------------------------------------------------------------- #
# Question
# --------------------------------------------------------------------------- #
class QuestionOptionSerializer(serializers.Serializer):
    """Used as a hint for `options` JSON content (not enforced by the DB)."""
    text = serializers.CharField()
    is_correct = serializers.BooleanField()


class TestQuestionSerializer(serializers.ModelSerializer):
    test_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = TestQuestion
        fields = (
            "id", "test", "test_id", "question_text", "question_type",
            "options", "correct_answer_data", "points",
        )
        read_only_fields = ("id", "test", "test_id")


class TestQuestionWriteSerializer(serializers.ModelSerializer):
    """Used when creating/updating a question via /tests/<test_id>/questions/."""
    class Meta:
        model = TestQuestion
        fields = (
            "id", "question_text", "question_type",
            "options", "correct_answer_data", "points",
        )
        read_only_fields = ("id",)


# --------------------------------------------------------------------------- #
# Test
# --------------------------------------------------------------------------- #
# Bounds of a quiz. Empty means: no time limit / unlimited attempts / 70 %.
DURATION_MESSAGE = "La durée doit être d'au moins 1 minute (laissez vide pour ne pas limiter le temps)."
PASSING_SCORE_MESSAGE = "Le score minimum doit être compris entre 0 et 100 %."
MAX_ATTEMPTS_MESSAGE = "Le nombre de tentatives doit être d'au moins 1 (laissez vide pour des tentatives illimitées)."


def _bounded_int(message: str, **bounds) -> serializers.IntegerField:
    # Bounds go through Django validators, which format their message with « % ».
    bound_message = message.replace("%", "%%")
    return serializers.IntegerField(
        required=False, allow_null=True, **bounds,
        error_messages={"min_value": bound_message, "max_value": bound_message, "invalid": message},
    )


class CourseTestSerializer(PlainTitleMixin, serializers.ModelSerializer):
    questions = TestQuestionWriteSerializer(many=True, required=False)
    section_id = serializers.IntegerField(read_only=True, allow_null=True)
    duration_minutes = _bounded_int(DURATION_MESSAGE, min_value=1)
    passing_score = _bounded_int(PASSING_SCORE_MESSAGE, min_value=0, max_value=100)
    max_attempts = _bounded_int(MAX_ATTEMPTS_MESSAGE, min_value=1)

    class Meta:
        model = CourseTest
        fields = (
            "id", "section", "section_id", "title", "description",
            "duration_minutes", "passing_score", "max_attempts",
            "questions",
        )
        read_only_fields = ("id", "section", "section_id")

    def create(self, validated_data: dict) -> CourseTest:
        questions = validated_data.pop("questions", [])
        test = CourseTest.objects.create(**validated_data)
        for q in questions:
            TestQuestion.objects.create(test=test, **q)
        return test

    def update(self, instance: CourseTest, validated_data: dict) -> CourseTest:
        questions = validated_data.pop("questions", None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        if questions is not None:
            # Replace strategy (mirrors FastAPI behaviour where questions list is sent again)
            instance.questions.all().delete()
            for q in questions:
                TestQuestion.objects.create(test=instance, **q)
        return instance


# --------------------------------------------------------------------------- #
# Lesson
# --------------------------------------------------------------------------- #
class CourseLessonSerializer(PlainTitleMixin, VideoUrlMixin, serializers.ModelSerializer):
    section_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = CourseLesson
        fields = (
            "id", "section", "section_id", "title", "type", "content_body",
            "video_url", "duration", "order", "is_completed",
            "created_at", "updated_at",
        )
        read_only_fields = ("id", "section", "section_id", "created_at", "updated_at")

    def validate(self, attrs):
        attrs = super().validate(attrs)
        # A lesson shows its video or its text, never what its former type left behind.
        new_type = attrs.get("type")
        if new_type == LessonType.TEXT:
            attrs["video_url"] = None
        elif new_type == LessonType.VIDEO and self.instance is not None and self.instance.type != new_type:
            attrs["content_body"] = None
        return attrs


# --------------------------------------------------------------------------- #
# Section
# --------------------------------------------------------------------------- #
class CourseSectionSerializer(serializers.ModelSerializer):
    lessons = CourseLessonSerializer(many=True, read_only=True)
    test = CourseTestSerializer(read_only=True)
    course_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = CourseSection
        fields = (
            "id", "course", "course_id", "title", "order",
            "content_type", "video_url", "text_content",
            "lessons", "test",
        )
        read_only_fields = ("id", "course", "course_id", "lessons", "test")


class CourseSectionWriteSerializer(PlainTitleMixin, VideoUrlMixin, serializers.ModelSerializer):
    """Allows creating a section together with an optional embedded test."""
    test = CourseTestSerializer(required=False, allow_null=True)
    video_url_help = SECTION_VIDEO_URL_HELP

    class Meta:
        model = CourseSection
        fields = (
            "id", "title", "order",
            "content_type", "video_url", "text_content",
            "test",
        )
        read_only_fields = ("id",)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        # Students see a section's video and its text: keep only what its type
        # shows, so a former text (or video) does not stay visible after a change.
        # The quiz of a section is never touched here (own endpoints).
        content_type = (
            attrs.get("content_type")
            or getattr(self.instance, "content_type", None)
            or CourseSectionType.TEXT
        )
        if content_type != CourseSectionType.VIDEO:
            attrs["video_url"] = None
        if content_type != CourseSectionType.TEXT:
            attrs["text_content"] = None
        return attrs

    def create(self, validated_data: dict) -> CourseSection:
        test_data = validated_data.pop("test", None)
        section = CourseSection.objects.create(**validated_data)
        if test_data:
            questions = test_data.pop("questions", [])
            test = CourseTest.objects.create(section=section, **test_data)
            for q in questions:
                TestQuestion.objects.create(test=test, **q)
        return section

    def update(self, instance: CourseSection, validated_data: dict) -> CourseSection:
        test_data = validated_data.pop("test", serializers.empty)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()

        # `test: null` means "no change": quizzes are edited and deleted through
        # their own endpoints (/tests/<id>), so a stale course form can't wipe one.
        if test_data not in (serializers.empty, None):
            questions = test_data.pop("questions", None)
            test, _ = CourseTest.objects.update_or_create(
                section=instance, defaults=test_data
            )
            if questions is not None:
                test.questions.all().delete()
                for q in questions:
                    TestQuestion.objects.create(test=test, **q)
        return instance


# --------------------------------------------------------------------------- #
# Course
# --------------------------------------------------------------------------- #
class CourseListSerializer(serializers.ModelSerializer):
    instructor = PublicUserSerializer(read_only=True)
    instructor_id = serializers.IntegerField(read_only=True)
    progress = serializers.SerializerMethodField()

    class Meta:
        model = Course
        fields = (
            "id", "title", "short_description", "description",
            "image_url", "price", "is_free", "category", "level",
            "status", "points_required_for_certificate",
            "objectives", "prerequisites",
            "instructor", "instructor_id", "progress",
            "created_at", "updated_at",
        )
        read_only_fields = ("id", "instructor", "instructor_id", "progress", "created_at", "updated_at")

    def get_progress(self, obj) -> float | None:
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if not user or not getattr(user, "is_authenticated", False):
            return None
        # Avoid circular import at module load time
        from apps.enrollments.models import Enrollment
        enrollment = Enrollment.objects.filter(user=user, course=obj).only("progress_percentage").first()
        return enrollment.progress_percentage if enrollment else None


class InstructorCourseSerializer(CourseListSerializer):
    """Instructor's own list: adds students and revenue (annotated by the view)."""
    students_count = serializers.IntegerField(read_only=True)
    revenue = serializers.FloatField(read_only=True)
    # Distinct students of all the trainer's courses (one student in two courses counts once).
    instructor_students_count = serializers.SerializerMethodField()

    class Meta(CourseListSerializer.Meta):
        fields = CourseListSerializer.Meta.fields + ("students_count", "revenue", "instructor_students_count")

    def get_instructor_students_count(self, obj) -> int | None:
        return getattr(obj, "instructor_students_count", None)


class CourseDetailSerializer(CourseListSerializer):
    sections = CourseSectionSerializer(many=True, read_only=True)

    class Meta(CourseListSerializer.Meta):
        fields = CourseListSerializer.Meta.fields + ("sections",)


class CourseWriteSerializer(PlainTitleMixin, serializers.ModelSerializer):
    class Meta:
        model = Course
        fields = (
            "id", "title", "description", "short_description", "image_url",
            "price", "is_free", "category", "level", "status",
            "objectives", "prerequisites", "points_required_for_certificate",
        )
        read_only_fields = ("id",)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        # Price rules, checked on creation and whenever the price or the
        # "free" flag is sent (a status-only PATCH leaves old courses alone).
        if self.instance is None or "price" in attrs or "is_free" in attrs:
            is_free = attrs.get("is_free", getattr(self.instance, "is_free", False))
            price = attrs.get("price", getattr(self.instance, "price", None))
            if price is not None and price < 0:
                raise serializers.ValidationError({"price": "Le prix ne peut pas être négatif."})
            if is_free:
                attrs["price"] = 0
            elif not price:
                raise serializers.ValidationError({
                    "price": "Indiquez un prix supérieur à 0 pour un cours payant, ou cochez « Cours gratuit ».",
                })
        return attrs
