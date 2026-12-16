"""
Course-related ViewSets.

Endpoint mapping (≈ FastAPI `course_router`):

    POST   /api/v1/courses/                                  create_course
    GET    /api/v1/courses/                                  public (catalogue)
    GET    /api/v1/courses/{id}/                             public (published or followed)
    PUT    /api/v1/courses/{id}/                             edit_own_course
    PATCH  /api/v1/courses/{id}/                             edit_own_course
    DELETE /api/v1/courses/{id}/                             delete_own_course
    POST   /api/v1/courses/{id}/publish/                     publish_course
    GET    /api/v1/courses/instructor/me/                    view_own_instructed_courses

    GET/POST  /api/v1/courses/{course_id}/sections/          create_course_section / view_course_sections
    GET/PUT/PATCH/DELETE /api/v1/sections/{id}/              view_course_section_detail / edit_course_section / delete_course_section

    GET/POST  /api/v1/sections/{section_id}/lessons/         create_course_lesson / view_course_lessons
    GET/PUT/PATCH/DELETE /api/v1/lessons/{id}/               view_course_lesson_detail / edit_course_lesson / delete_course_lesson

    POST   /api/v1/sections/{section_id}/tests/              create_course_test
    GET    /api/v1/sections/{section_id}/tests/              view_course_test
    GET/PUT/PATCH/DELETE /api/v1/tests/{id}/                 view_course_test / edit_course_test / delete_course_test

    GET/POST  /api/v1/tests/{test_id}/questions/             create_test_question / view_test_questions
    GET/PUT/PATCH/DELETE /api/v1/questions/{id}/             view_test_questions / edit_test_question / delete_test_question
"""
from __future__ import annotations

from django.http import Http404
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from apps.audit.models import AuditAction
from apps.audit.services import record
from apps.permissions.permissions import HasPermission, IsAdminRole

from . import access
from . import services as course_services
from . import permissions_helpers as perm_helpers


def _require(request, view, permission_name: str) -> None:
    """Raise PermissionDenied if `request.user` lacks `permission_name`."""
    if not HasPermission.with_name(permission_name)().has_permission(request, view):
        view.permission_denied(request, message="Vous n'avez pas les droits nécessaires pour cette action.")


from .models import (
    Category,
    Course,
    CourseLesson,
    CourseSection,
    CourseStatus,
    CourseTest,
    TestQuestion,
)
from .serializers import (
    CategorySerializer,
    CourseDetailSerializer,
    CourseLessonSerializer,
    CourseListSerializer,
    CourseSectionSerializer,
    CourseSectionWriteSerializer,
    CourseTestSerializer,
    CourseWriteSerializer,
    InstructorCourseSerializer,
    TestQuestionSerializer,
    TestQuestionWriteSerializer,
)


# Journal codes for categories (labels kept by the audit app).
CATEGORY_CREATED = getattr(AuditAction, "CATEGORY_CREATED", "category.created")
CATEGORY_UPDATED = getattr(AuditAction, "CATEGORY_UPDATED", "category.updated")
CATEGORY_DELETED = getattr(AuditAction, "CATEGORY_DELETED", "category.deleted")


class FrenchNotFoundMixin:
    """« Ce cours est introuvable… » instead of Django's « No Course matches the given query. »"""

    not_found_message = "Élément introuvable."

    def get_object(self):
        try:
            return super().get_object()
        except Http404:
            raise NotFound(self.not_found_message)


def _record_course_status(user, course, old_status) -> None:
    if course.status != old_status:
        record(user, AuditAction.COURSE_STATUS_CHANGED, target_type="course",
               target_id=course.id, target_label=course.title, old=old_status, new=course.status)


# --------------------------------------------------------------------------- #
# Categories (admin-managed; public read)
# --------------------------------------------------------------------------- #
def _yes_no(value) -> str:
    return "oui" if value else "non"


class CategoryViewSet(FrenchNotFoundMixin, viewsets.ModelViewSet):
    not_found_message = "Cette catégorie est introuvable : elle a peut-être été supprimée."
    queryset = Category.objects.all()
    serializer_class = CategorySerializer
    search_fields = ["name"]
    ordering_fields = ["name", "created_at"]

    def get_permissions(self):
        if self.action in {"list", "retrieve"}:
            return [AllowAny()]
        return [IsAuthenticated(), IsAdminRole()]

    def get_queryset(self):
        qs = super().get_queryset()
        # Public listing only exposes active categories; admins see everything.
        if self.action == "list":
            user = self.request.user
            role = getattr(user, "role", None) if user and user.is_authenticated else None
            if not (role and role.name in ("admin", "super_admin")):
                qs = qs.filter(is_active=True)
        return qs

    def perform_create(self, serializer):
        category = serializer.save()
        record(self.request.user, CATEGORY_CREATED, target_type="category",
               target_id=category.id, target_label=category.name)

    def perform_update(self, serializer):
        # Courses store their category by name: carry a rename over to them.
        before = serializer.instance
        old = {"Nom": before.name, "Description": before.description or "",
               "Visible dans le catalogue": _yes_no(before.is_active)}
        old_name = before.name
        category = serializer.save()
        renamed = 0
        if category.name != old_name:
            renamed = Course.objects.filter(category=old_name).update(category=category.name)
        new = {"Nom": category.name, "Description": category.description or "",
               "Visible dans le catalogue": _yes_no(category.is_active)}
        changes = {k: {"old": old[k], "new": new[k]} for k in old if old[k] != new[k]}
        if changes:
            record(self.request.user, CATEGORY_UPDATED, target_type="category",
                   target_id=category.id, target_label=category.name,
                   changes=changes, courses_renamed=renamed)

    def destroy(self, request, *args, **kwargs):
        category = self.get_object()
        used = Course.objects.filter(category=category.name).count()
        if used:
            return Response(
                {"detail": f"Cette catégorie est utilisée par {used} cours : changez leur catégorie "
                           "ou désactivez-la plutôt que de la supprimer."},
                status=status.HTTP_409_CONFLICT,
            )
        record(request.user, CATEGORY_DELETED, target_type="category",
               target_id=category.id, target_label=category.name)
        return super().destroy(request, *args, **kwargs)


# --------------------------------------------------------------------------- #
# Courses
# --------------------------------------------------------------------------- #
class CourseViewSet(FrenchNotFoundMixin, viewsets.ModelViewSet):
    not_found_message = "Ce cours est introuvable : il a peut-être été supprimé."
    queryset = Course.objects.select_related("instructor", "instructor__role").all()

    # list and retrieve are public (catalogue): see get_permissions.
    permission_map = {
        "create": "create_course",
        "update": "edit_own_course",
        "partial_update": "edit_own_course",
        "destroy": "delete_own_course",
        "publish": "publish_course",
        "instructor_me": "view_own_instructed_courses",
        "students": "view_own_instructed_courses",
        "my_enrolled": "view_own_enrolled_courses",
        "list_sections": "view_course_sections",
        "create_section": "create_course_section",
    }

    filterset_fields = ["status", "category", "level", "is_free"]
    # Catalogue search: title, descriptions, category and trainer's name.
    search_fields = ["title", "short_description", "description", "category", "instructor__name"]
    ordering_fields = ["created_at", "updated_at", "title", "price"]

    def get_serializer_class(self):
        if self.action == "list":
            return CourseListSerializer
        if self.action == "retrieve":
            return CourseDetailSerializer
        if self.action in {"create", "update", "partial_update"}:
            return CourseWriteSerializer
        return CourseDetailSerializer

    def get_permissions(self):
        # Public read access for list/retrieve (catalog browsing).
        if self.action in {"list", "retrieve"}:
            return [AllowAny()]
        permission_classes = [IsAuthenticated]
        perm_name = self.permission_map.get(self.action)
        if perm_name:
            permission_classes.append(HasPermission.with_name(perm_name))
        return [p() for p in permission_classes]

    def get_queryset(self):
        qs = super().get_queryset()
        if self.action == "list":
            status_filter = self.request.query_params.get("status", CourseStatus.PUBLISHED)
            if status_filter:
                qs = qs.filter(status=status_filter)
        return qs

    def retrieve(self, request, *args, **kwargs):
        course = self.get_object()
        level = access.content_level(request.user, course)
        # Drafts are hidden from the public, but students already enrolled
        # keep their access when the instructor unpublishes the course.
        if course.status != CourseStatus.PUBLISHED and level == access.OUTLINE:
            raise NotFound(self.not_found_message)
        data = CourseDetailSerializer(course, context=self.get_serializer_context()).data
        readable = access.readable_quizzes(request.user, course, level)
        return Response(access.redact_course(data, level, readable))

    # --- Custom create / update / destroy with ownership semantics ---
    def perform_create(self, serializer):
        serializer.save(instructor=self.request.user)

    def update(self, request, *args, **kwargs):
        course = self.get_object()
        perm_helpers.assert_can_edit_course(request.user, course)
        if request.data.get("status") == CourseStatus.PUBLISHED and course.status != CourseStatus.PUBLISHED:
            error = course_services.publish_error(course)
            if error:
                return Response({"detail": error}, status=status.HTTP_400_BAD_REQUEST)
        # PUT is treated as a partial update: the course list sends only the
        # new status (« Brouillon »), the editor sends every field anyway.
        kwargs["partial"] = True
        return super().update(request, *args, **kwargs)

    def perform_update(self, serializer):
        old_status = serializer.instance.status
        course = serializer.save()
        _record_course_status(self.request.user, course, old_status)

    def destroy(self, request, *args, **kwargs):
        course = self.get_object()
        perm_helpers.assert_can_edit_course(request.user, course)
        error = course_services.delete_error(course)
        if error:
            return Response({"detail": error}, status=status.HTTP_409_CONFLICT)
        record(request.user, AuditAction.COURSE_DELETED, target_type="course",
               target_id=course.id, target_label=course.title,
               instructor=getattr(course.instructor, "email", ""))
        return super().destroy(request, *args, **kwargs)

    # --- Custom actions ---
    @action(detail=True, methods=["post"], url_path="publish")
    def publish(self, request, pk=None):
        course = self.get_object()
        perm_helpers.assert_can_edit_course(request.user, course)
        error = course_services.publish_error(course)
        if error:
            return Response({"detail": error}, status=status.HTTP_400_BAD_REQUEST)
        old_status = course.status
        course.status = CourseStatus.PUBLISHED
        course.save(update_fields=["status", "updated_at"])
        _record_course_status(request.user, course, old_status)
        return Response(CourseDetailSerializer(course).data)

    @action(detail=False, methods=["get"], url_path="instructor/me")
    def instructor_me(self, request):
        qs = course_services.with_instructor_metrics(self.get_queryset().filter(instructor=request.user))
        page = self.paginate_queryset(qs)
        serializer = InstructorCourseSerializer(page or qs, many=True, context=self.get_serializer_context())
        return self.get_paginated_response(serializer.data) if page is not None else Response(serializer.data)

    @action(detail=True, methods=["get"], url_path="students")
    def students(self, request, pk=None):
        """Instructor view: enrolled students with progress and quiz results."""
        course = self.get_object()
        if not access.can_manage_course(request.user, course):
            raise PermissionDenied("Seul le formateur du cours peut voir ses étudiants.")
        return Response(course_services.course_students(course))

    # --- Nested: sections of a course ---
    @action(detail=True, methods=["get", "post"], url_path="sections")
    def sections(self, request, pk=None):
        course = self.get_object()
        if request.method == "GET":
            self.action = "list_sections"
            self.check_permissions(request)
            level = access.assert_can_view_content(request.user, course)
            qs = course.sections.all()
            data = CourseSectionSerializer(qs, many=True).data
            readable = access.readable_quizzes(request.user, course, level)
            return Response([access.redact_section(d, level, readable) for d in data])

        # POST -> create section
        self.action = "create_section"
        self.check_permissions(request)
        perm_helpers.assert_can_edit_course(request.user, course)
        serializer = CourseSectionWriteSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        section = serializer.save(course=course)
        return Response(
            CourseSectionSerializer(section).data, status=status.HTTP_201_CREATED
        )


# --------------------------------------------------------------------------- #
# Sections — detail / update / delete
# --------------------------------------------------------------------------- #
class CourseSectionViewSet(
    FrenchNotFoundMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    not_found_message = "Cette section est introuvable : elle a peut-être été supprimée."
    queryset = CourseSection.objects.select_related("course", "test").prefetch_related("lessons")

    permission_map = {
        "retrieve": "view_course_section_detail",
        "update": "edit_course_section",
        "partial_update": "edit_course_section",
        "destroy": "delete_course_section",
        "lessons": None,  # GET: view_course_lessons / POST: create_course_lesson
    }

    def get_serializer_class(self):
        if self.action in {"update", "partial_update"}:
            return CourseSectionWriteSerializer
        return CourseSectionSerializer

    def get_permissions(self):
        permission_classes = [IsAuthenticated]
        perm_name = self.permission_map.get(self.action)
        if perm_name:
            permission_classes.append(HasPermission.with_name(perm_name))
        return [p() for p in permission_classes]

    def retrieve(self, request, *args, **kwargs):
        section = self.get_object()
        level = access.assert_can_view_content(request.user, section.course)
        readable = access.readable_quizzes(request.user, section.course, level)
        return Response(access.redact_section(CourseSectionSerializer(section).data, level, readable))

    def update(self, request, *args, **kwargs):
        perm_helpers.assert_can_edit_section(request.user, self.get_object())
        return super().update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        perm_helpers.assert_can_edit_section(request.user, self.get_object())
        return super().destroy(request, *args, **kwargs)

    # --- Nested: lessons of a section ---
    @action(detail=True, methods=["get", "post"], url_path="lessons")
    def lessons(self, request, pk=None):
        section = self.get_object()
        if request.method == "GET":
            _require(request, self, "view_course_lessons")
            access.assert_can_view_content(request.user, section.course)
            qs = section.lessons.all()
            return Response(CourseLessonSerializer(qs, many=True).data)

        # POST -> create lesson
        _require(request, self, "create_course_lesson")
        perm_helpers.assert_can_edit_section(request.user, section)
        serializer = CourseLessonSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        lesson = serializer.save(section=section)
        return Response(CourseLessonSerializer(lesson).data, status=status.HTTP_201_CREATED)

    # --- Nested: test of a section ---
    @action(detail=True, methods=["get", "post"], url_path="tests")
    def test(self, request, pk=None):
        section = self.get_object()
        if request.method == "GET":
            _require(request, self, "view_course_test")
            level = access.assert_can_view_content(request.user, section.course)
            test_obj = getattr(section, "test", None)
            if not test_obj:
                return Response({}, status=status.HTTP_200_OK)
            readable = access.readable_quizzes(request.user, section.course, level)
            return Response(access.redact_test(CourseTestSerializer(test_obj).data, level, readable))

        _require(request, self, "create_course_test")
        perm_helpers.assert_can_edit_section(request.user, section)
        serializer = CourseTestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        test_obj = serializer.save(section=section)
        return Response(CourseTestSerializer(test_obj).data, status=status.HTTP_201_CREATED)


# --------------------------------------------------------------------------- #
# Lessons
# --------------------------------------------------------------------------- #
class CourseLessonViewSet(
    FrenchNotFoundMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    not_found_message = "Cette leçon est introuvable : elle a peut-être été supprimée."
    queryset = CourseLesson.objects.select_related("section", "section__course").all()
    serializer_class = CourseLessonSerializer

    permission_map = {
        "retrieve": "view_course_lesson_detail",
        "update": "edit_course_lesson",
        "partial_update": "edit_course_lesson",
        "destroy": "delete_course_lesson",
    }

    def get_permissions(self):
        permission_classes = [IsAuthenticated]
        perm_name = self.permission_map.get(self.action)
        if perm_name:
            permission_classes.append(HasPermission.with_name(perm_name))
        return [p() for p in permission_classes]

    def retrieve(self, request, *args, **kwargs):
        lesson = self.get_object()
        access.assert_can_view_content(request.user, lesson.section.course)
        return Response(CourseLessonSerializer(lesson).data)

    def update(self, request, *args, **kwargs):
        perm_helpers.assert_can_edit_lesson(request.user, self.get_object())
        return super().update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        perm_helpers.assert_can_edit_lesson(request.user, self.get_object())
        return super().destroy(request, *args, **kwargs)


# --------------------------------------------------------------------------- #
# Tests
# --------------------------------------------------------------------------- #
def _test_level(user, test_obj) -> str:
    """Access level for a test; standalone tests (no section) are admin-only."""
    if test_obj.section_id is None:
        if user.is_superuser or access._is_admin(user):
            return access.FULL
        raise PermissionDenied("Vous n'êtes pas autorisé à consulter ce quiz.")
    return access.assert_can_view_content(user, test_obj.section.course)


class CourseTestViewSet(
    FrenchNotFoundMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    not_found_message = "Ce quiz est introuvable : il a peut-être été supprimé."
    queryset = CourseTest.objects.select_related("section", "section__course").prefetch_related("questions")
    serializer_class = CourseTestSerializer

    permission_map = {
        "retrieve": "view_course_test",
        "update": "edit_course_test",
        "partial_update": "edit_course_test",
        "destroy": "delete_course_test",
    }

    def get_permissions(self):
        permission_classes = [IsAuthenticated]
        perm_name = self.permission_map.get(self.action)
        if perm_name:
            permission_classes.append(HasPermission.with_name(perm_name))
        return [p() for p in permission_classes]

    def retrieve(self, request, *args, **kwargs):
        test_obj = self.get_object()
        level = _test_level(request.user, test_obj)
        readable = access.readable_quizzes(request.user, test_obj.section.course, level) if test_obj.section_id else ()
        return Response(access.redact_test(CourseTestSerializer(test_obj).data, level, readable))

    def update(self, request, *args, **kwargs):
        perm_helpers.assert_can_edit_test(request.user, self.get_object())
        return super().update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        perm_helpers.assert_can_edit_test(request.user, self.get_object())
        return super().destroy(request, *args, **kwargs)

    @action(detail=True, methods=["get", "post"], url_path="questions")
    def questions(self, request, pk=None):
        test_obj = self.get_object()
        if request.method == "GET":
            _require(request, self, "view_test_questions")
            level = _test_level(request.user, test_obj)
            access.assert_can_read_questions(request.user, test_obj, level)
            data = TestQuestionSerializer(test_obj.questions.all(), many=True).data
            return Response([access.redact_question(q, level) for q in data])

        _require(request, self, "create_test_question")
        perm_helpers.assert_can_edit_test(request.user, test_obj)
        serializer = TestQuestionWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        question = serializer.save(test=test_obj)
        return Response(TestQuestionSerializer(question).data, status=status.HTTP_201_CREATED)


# --------------------------------------------------------------------------- #
# Questions
# --------------------------------------------------------------------------- #
class TestQuestionViewSet(
    FrenchNotFoundMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    not_found_message = "Cette question est introuvable : elle a peut-être été supprimée."
    queryset = TestQuestion.objects.select_related("test", "test__section", "test__section__course").all()
    serializer_class = TestQuestionSerializer

    permission_map = {
        "retrieve": "view_test_questions",
        "update": "edit_test_question",
        "partial_update": "edit_test_question",
        "destroy": "delete_test_question",
    }

    def get_serializer_class(self):
        if self.action in {"update", "partial_update"}:
            return TestQuestionWriteSerializer
        return TestQuestionSerializer

    def get_permissions(self):
        permission_classes = [IsAuthenticated]
        perm_name = self.permission_map.get(self.action)
        if perm_name:
            permission_classes.append(HasPermission.with_name(perm_name))
        return [p() for p in permission_classes]

    def retrieve(self, request, *args, **kwargs):
        question = self.get_object()
        level = _test_level(request.user, question.test)
        access.assert_can_read_questions(request.user, question.test, level)
        return Response(access.redact_question(TestQuestionSerializer(question).data, level))

    def update(self, request, *args, **kwargs):
        perm_helpers.assert_can_edit_question(request.user, self.get_object())
        return super().update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        perm_helpers.assert_can_edit_question(request.user, self.get_object())
        return super().destroy(request, *args, **kwargs)
