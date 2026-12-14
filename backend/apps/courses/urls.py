from django.urls import include, path
from config.routers import OptionalSlashRouter

from .views import (
    CategoryViewSet,
    CourseLessonViewSet,
    CourseSectionViewSet,
    CourseTestViewSet,
    CourseViewSet,
    TestQuestionViewSet,
)

# Use OptionalSlashRouter (no API root view, optional trailing slash) so both
# `/courses/` and `/courses` work — matches what the front-end already sends.
nested_router = OptionalSlashRouter()
nested_router.register("sections", CourseSectionViewSet, basename="course-section")
nested_router.register("lessons", CourseLessonViewSet, basename="course-lesson")
nested_router.register("tests", CourseTestViewSet, basename="course-test")
nested_router.register("questions", TestQuestionViewSet, basename="test-question")

courses_router = OptionalSlashRouter()
courses_router.register("courses", CourseViewSet, basename="course")
courses_router.register("categories", CategoryViewSet, basename="category")

# IMPORTANT: list nested router FIRST so /courses/sections/... is matched before
# the CourseViewSet detail route /courses/<pk> would swallow it.
urlpatterns = [
    path("courses/", include(nested_router.urls)),
] + courses_router.urls

# --- Administration: moderation of every course (admins and super admins) ---
from django.urls import re_path  # noqa: E402

from .views_admin import (  # noqa: E402
    AdminCourseDetailView,
    AdminCourseListView,
    AdminCourseOptionsView,
)

urlpatterns += [
    re_path(r"^admin/courses/?$", AdminCourseListView.as_view(), name="admin-courses"),
    re_path(r"^admin/courses/options/?$", AdminCourseOptionsView.as_view(), name="admin-courses-options"),
    re_path(r"^admin/courses/(?P<pk>\d+)/?$", AdminCourseDetailView.as_view(), name="admin-course-detail"),
]
