"""
URLs for enrollments + progression + certificates.

These are mounted under `/api/v1/courses/` to match the FastAPI router prefix.
"""
from django.urls import path

from .views import (
    CertificateDetailView,
    CheckAndIssueCertificateView,
    EnrollmentRightsView,
    EnrollView,
    GrantExtraAttemptView,
    IssueUserCourseCertificateView,
    MarkLessonCompletedView,
    MarkSectionCompletedView,
    MyCertificatesView,
    MyCourseCertificateView,
    MyCourseProgressView,
    MyEnrolledCoursesView,
    SaveTestDraftView,
    StartTestView,
    SubmitTestAttemptView,
    TestCorrectionView,
    UnenrollView,
    UserCertificatesView,
)

urlpatterns = [
    # Enrollment
    path("<int:course_id>/enroll", EnrollView.as_view(), name="course-enroll"),
    path("<int:course_id>/unenroll", UnenrollView.as_view(), name="course-unenroll"),
    path("me/enrolled", MyEnrolledCoursesView.as_view(), name="my-enrolled-courses"),
    path("me/enrollment-rights", EnrollmentRightsView.as_view(), name="my-enrollment-rights"),
    # Progression
    path(
        "<int:course_id>/me/progress",
        MyCourseProgressView.as_view(),
        name="my-course-progress",
    ),
    path(
        "<int:course_id>/lessons/<int:lesson_id>/complete",
        MarkLessonCompletedView.as_view(),
        name="mark-lesson-completed",
    ),
    path(
        "<int:course_id>/sections/<int:section_id>/complete",
        MarkSectionCompletedView.as_view(),
        name="mark-section-completed",
    ),
    path(
        "<int:course_id>/tests/<int:test_id>/start",
        StartTestView.as_view(),
        name="start-test",
    ),
    path(
        "<int:course_id>/tests/<int:test_id>/draft",
        SaveTestDraftView.as_view(),
        name="save-test-draft",
    ),
    path(
        "<int:course_id>/tests/<int:test_id>/students/<int:user_id>/extra-attempt",
        GrantExtraAttemptView.as_view(),
        name="grant-extra-attempt",
    ),
    path(
        "<int:course_id>/tests/<int:test_id>/attempt",
        SubmitTestAttemptView.as_view(),
        name="submit-test-attempt",
    ),
    path(
        "<int:course_id>/tests/<int:test_id>/correction",
        TestCorrectionView.as_view(),
        name="test-correction",
    ),
    # Certificates
    path(
        "<int:course_id>/me/check-certificate",
        CheckAndIssueCertificateView.as_view(),
        name="check-and-issue-certificate",
    ),
    path(
        "<int:course_id>/certificate",
        MyCourseCertificateView.as_view(),
        name="my-course-certificate",
    ),
    path("me/certificates", MyCertificatesView.as_view(), name="my-certificates"),
    path(
        "<int:course_id>/users/<int:user_id>/certificates/",
        IssueUserCourseCertificateView.as_view(),
        name="issue-user-course-certificate",
    ),
    path(
        "users/<int:user_id>/certificates/",
        UserCertificatesView.as_view(),
        name="user-certificates",
    ),
    path(
        "certificates/<int:certificate_id>",
        CertificateDetailView.as_view(),
        name="certificate-detail",
    ),
]
