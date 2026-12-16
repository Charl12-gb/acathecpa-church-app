"""
Enrollment, progression and certificate endpoints.

Mirrors the FastAPI endpoints, mounted at:

    /api/v1/courses/{course_id}/enroll                  POST
    /api/v1/courses/{course_id}/unenroll                POST
    /api/v1/courses/me/enrolled                         GET
    /api/v1/courses/me/certificates                     GET
    /api/v1/courses/{course_id}/me/progress             GET
    /api/v1/courses/{course_id}/lessons/{lesson_id}/complete   POST
    /api/v1/courses/{course_id}/sections/{section_id}/complete POST
    /api/v1/courses/me/enrollment-rights                GET
    /api/v1/courses/{course_id}/tests/{test_id}/start          POST
    /api/v1/courses/{course_id}/tests/{test_id}/draft          PUT
    /api/v1/courses/{course_id}/tests/{test_id}/attempt        POST
    /api/v1/courses/{course_id}/tests/{test_id}/students/{user_id}/extra-attempt  POST
    /api/v1/courses/{course_id}/me/check-certificate    POST
    /api/v1/courses/{course_id}/certificate             GET
    /api/v1/courses/{course_id}/users/{user_id}/certificates/  POST  (issue)
    /api/v1/courses/users/{user_id}/certificates/       GET
    /api/v1/courses/certificates/{certificate_id}       GET
    /api/v1/certificates/verify/{code}                  GET   (public)
"""
from __future__ import annotations

from django.http import HttpResponse
from rest_framework import status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.courses.access import can_manage_course
from apps.courses.models import Course
from apps.courses.serializers import CourseListSerializer
from apps.audit.models import AuditAction
from apps.audit.services import record
from apps.permissions.permissions import HasPermission, IsAdminRole, check_permission

from . import services
from .certificate_pdf import render_certificate_pdf
from .models import Certificate, CertificateSettings, Enrollment
from .serializers import (
    CertificateDisplaySerializer,
    CertificateSerializer,
    CertificateSettingsSerializer,
    CertificateVerificationSerializer,
    EnrollmentProgressSerializer,
    TestAttemptInputSerializer,
)


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _is_admin(user) -> bool:
    role = getattr(user, "role", None)
    return bool(role and role.name in ("admin", "super_admin"))


def _perm(name: str):
    return [IsAuthenticated, HasPermission.with_name(name)]


def _int_param(request, name: str, default: int) -> int:
    try:
        return max(0, int(request.query_params.get(name, default)))
    except (TypeError, ValueError):
        return default


# Messages des refus liés aux quiz (codes renvoyés par les services).
MAX_ATTEMPTS_MESSAGE = (
    "Vous avez utilisé toutes vos tentatives. Contactez votre formateur : "
    "il peut vous en accorder une de plus."
)
QUIZ_ERRORS = {
    "NotEnrolled": (status.HTTP_403_FORBIDDEN, "Vous n'êtes pas inscrit à ce cours."),
    "TestNotInCourse": (status.HTTP_404_NOT_FOUND, "Ce quiz n'appartient pas à ce cours."),
    "MaxAttemptsReached": (status.HTTP_400_BAD_REQUEST, MAX_ATTEMPTS_MESSAGE),
    "QuizNotStarted": (
        status.HTTP_400_BAD_REQUEST,
        "Commencez le quiz avant d'envoyer vos réponses.",
    ),
    "TimeUp": (
        status.HTTP_400_BAD_REQUEST,
        "Le temps de ce quiz est écoulé : votre tentative a été enregistrée avec "
        "les réponses reçues à temps.",
    ),
    "NothingToResume": (
        status.HTTP_409_CONFLICT,
        "Le temps de ce quiz est écoulé : votre tentative a été enregistrée avec "
        "les réponses reçues à temps.",
    ),
}


def _quiz_error(code: str) -> Response:
    http_status, message = QUIZ_ERRORS[code]
    return Response({"detail": message, "code": code}, status=http_status)


# --------------------------------------------------------------------------- #
# Enrollment
# --------------------------------------------------------------------------- #
class EnrollView(APIView):
    permission_classes = [IsAuthenticated, HasPermission.with_name("enroll_in_course")]

    def post(self, request, course_id: int):
        result = services.enroll_student_in_course(course_id, request.user.id)
        if isinstance(result, str):
            mapping = {
                "NotFound": (
                    status.HTTP_404_NOT_FOUND,
                    "Cette formation n'existe pas ou n'est plus disponible.",
                ),
                "CourseNotPublished": (
                    status.HTTP_400_BAD_REQUEST,
                    "Cette formation n'est pas ouverte aux inscriptions pour le moment.",
                ),
                "AlreadyEnrolled": (
                    status.HTTP_400_BAD_REQUEST,
                    "Vous êtes déjà inscrit à cette formation.",
                ),
                "PaymentRequired": (
                    status.HTTP_402_PAYMENT_REQUIRED,
                    "Cette formation est payante : réglez-la pour vous inscrire.",
                ),
            }
            code, message = mapping.get(
                result, (status.HTTP_400_BAD_REQUEST, "L'inscription n'a pas pu aboutir.")
            )
            return Response({"detail": message, "code": result}, status=code)

        return Response(
            {
                "detail": "Inscription réussie.",
                "user_id": result.user_id,
                "course_id": result.course_id,
                "enrolled_at": result.enrolled_at,
            },
            status=status.HTTP_201_CREATED,
        )


class UnenrollView(APIView):
    """L'étudiant quitte une formation gratuite (sa progression est effacée)."""

    permission_classes = [IsAuthenticated, HasPermission.with_name("unenroll_from_course")]

    def post(self, request, course_id: int):
        result = services.unenroll_student_from_course(course_id, request.user.id)
        if result == "NotEnrolled":
            return Response(
                {"detail": "Vous n'êtes pas inscrit à ce cours.", "code": result},
                status=status.HTTP_404_NOT_FOUND,
            )
        if result == "PaidCourse":
            return Response(
                {
                    "detail": "Cette formation est payante : pour vous en désinscrire, "
                    "contactez l'académie.",
                    "code": result,
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        if result == "QuizAlreadyTaken":
            # Se réinscrire remettrait les tentatives à zéro, après avoir vu la correction.
            return Response(
                {
                    "detail": "Vous avez déjà passé un quiz de cette formation : la désinscription "
                    "n'est plus possible. Contactez l'académie si besoin.",
                    "code": result,
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        return Response({"detail": "Vous êtes désinscrit de cette formation."})


class EnrollmentRightsView(APIView):
    """Ce que l'utilisateur connecté peut faire : s'inscrire, se désinscrire.

    Sert à n'afficher que les boutons utiles (le contrôle reste fait par
    EnrollView et UnenrollView).
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({
            "can_enroll": check_permission(request.user, "enroll_in_course"),
            "can_unenroll": check_permission(request.user, "unenroll_from_course"),
        })


class MyEnrolledCoursesView(APIView):
    """Cours suivis, avec l'activité de l'étudiant (pas celle du formateur)."""

    permission_classes = [
        IsAuthenticated,
        HasPermission.with_name("view_own_enrolled_courses"),
    ]

    def get(self, request):
        skip = _int_param(request, "skip", 0)
        limit = _int_param(request, "limit", 100)
        courses = services.get_user_enrolled_courses(request.user.id, skip, limit)
        enrollments = {
            e.course_id: e
            for e in Enrollment.objects.filter(
                user_id=request.user.id, course_id__in=[c.id for c in courses]
            )
        }
        certificates = dict(
            Certificate.objects.filter(user_id=request.user.id).values_list("course_id", "id")
        )
        data = CourseListSerializer(courses, many=True).data
        for row in data:
            enrollment = enrollments.get(row["id"])
            if not enrollment:
                continue
            activity = services.last_activity(enrollment)
            row["progress"] = enrollment.progress_percentage
            row["enrollment"] = {
                "enrolled_at": enrollment.enrolled_at,
                "last_activity_at": activity.isoformat() if activity else None,
                "progress_percentage": enrollment.progress_percentage,
                "completed_at": enrollment.completed_at,
                "certificate_id": certificates.get(row["id"]),
            }
        return Response(data)


# --------------------------------------------------------------------------- #
# Progression
# --------------------------------------------------------------------------- #
class MyCourseProgressView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, course_id: int):
        # Quiz minuté abandonné fermé, sections et pourcentage recalculés (sous verrou).
        enrollment = services.refresh_progress(request.user.id, course_id)
        if not enrollment:
            return Response(
                {"detail": "Vous n'êtes pas inscrit à ce cours."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(EnrollmentProgressSerializer(enrollment).data)


class MarkLessonCompletedView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, course_id: int, lesson_id: int):
        enrollment = services.mark_lesson_completed(
            request.user.id, course_id, lesson_id
        )
        if not enrollment:
            return Response(
                {"detail": "Inscription introuvable."},
                status=status.HTTP_404_NOT_FOUND,
            )
        if enrollment == "LessonNotInCourse":
            return Response(
                {"detail": "Cette leçon n'appartient pas à ce cours."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(EnrollmentProgressSerializer(enrollment).data)


class MarkSectionCompletedView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, course_id: int, section_id: int):
        enrollment = services.mark_section_completed(
            request.user.id, course_id, section_id
        )
        if not enrollment:
            return Response(
                {"detail": "Inscription introuvable."},
                status=status.HTTP_404_NOT_FOUND,
            )
        if enrollment == "SectionNotInCourse":
            return Response(
                {"detail": "Cette section n'appartient pas à ce cours."},
                status=status.HTTP_404_NOT_FOUND,
            )
        if enrollment == "SectionNotFinished":
            return Response(
                {"detail": "Terminez toutes les leçons et réussissez le quiz de cette section."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(EnrollmentProgressSerializer(enrollment).data)


class StartTestView(APIView):
    """L'étudiant commence (ou reprend) un quiz : l'API garde l'heure de départ."""

    permission_classes = [IsAuthenticated]

    def post(self, request, course_id: int, test_id: int):
        # {"resume": true} : reprendre la tentative en cours, jamais en commencer une autre.
        resume_only = request.data.get("resume") is True
        result = services.start_test(request.user.id, course_id, test_id, resume_only=resume_only)
        if isinstance(result, str):
            return _quiz_error(result)
        # Les questions d'un quiz chronométré ne sont lisibles qu'à partir d'ici.
        test = services.get_course_test(course_id, test_id)
        return Response({**result, "questions": services.quiz_questions(test)})


class SaveTestDraftView(APIView):
    """Réponses enregistrées pendant le quiz (comptées si le temps s'écoule)."""

    permission_classes = [IsAuthenticated]

    def put(self, request, course_id: int, test_id: int):
        serializer = TestAttemptInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        answers = {a["question_id"]: a.get("answer") for a in serializer.validated_data["answers"]}
        result = services.save_test_draft(request.user.id, course_id, test_id, answers)
        if isinstance(result, str):
            return _quiz_error(result)
        return Response(result)


class SubmitTestAttemptView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, course_id: int, test_id: int):
        serializer = TestAttemptInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        answers = {a["question_id"]: a.get("answer") for a in data["answers"]}
        result = services.record_test_attempt(
            user_id=request.user.id,
            course_id=course_id,
            test_id=test_id,
            answers=answers,
        )
        if isinstance(result, str):
            return _quiz_error(result)
        return Response(EnrollmentProgressSerializer(result).data)


class GrantExtraAttemptView(APIView):
    """Le formateur du cours (ou un admin) accorde une tentative de plus à un
    étudiant qui a utilisé toutes les siennes sans réussir le quiz."""

    permission_classes = [IsAuthenticated]

    def post(self, request, course_id: int, test_id: int, user_id: int):
        course = Course.objects.filter(pk=course_id).first()
        if not course:
            return Response(
                {"detail": "Cette formation est introuvable."}, status=status.HTTP_404_NOT_FOUND
            )
        if not can_manage_course(request.user, course):
            raise PermissionDenied(
                "Seul le formateur du cours ou un administrateur peut accorder une tentative."
            )
        result = services.grant_extra_attempt(course_id, test_id, user_id)
        if isinstance(result, str):
            code, message = {
                "NotEnrolled": (status.HTTP_404_NOT_FOUND, "Cet étudiant n'est pas inscrit à ce cours."),
                "TestNotInCourse": (status.HTTP_404_NOT_FOUND, "Ce quiz n'appartient pas à ce cours."),
                "Unlimited": (status.HTTP_400_BAD_REQUEST, "Ce quiz n'a pas de limite de tentatives."),
                "AlreadyPassed": (status.HTTP_400_BAD_REQUEST, "Cet étudiant a déjà réussi ce quiz."),
                "AttemptsLeft": (
                    status.HTTP_400_BAD_REQUEST,
                    "Cet étudiant a encore une tentative à utiliser.",
                ),
            }[result]
            return Response({"detail": message, "code": result}, status=code)

        test = services.get_course_test(course_id, test_id)
        student = result.user
        student_name = student.name or student.email.split("@")[0]
        allowed = services.allowed_attempts(result, test)
        record(
            request.user,
            "course.quiz_attempt_granted",
            target_type="course",
            target_id=course.id,
            target_label=f"{course.title} · {test.title} · {student_name}",
            student_id=student.id,
            student_email=student.email,
            test_id=test.id,
            attempts_allowed=allowed,
        )
        return Response({
            "detail": f"Une tentative de plus a été accordée à {student_name}.",
            "user_id": student.id,
            "test_id": test.id,
            "attempts_allowed": allowed,
            "extra_attempts": services.extra_attempts_for(result, test.id),
        })


class TestCorrectionView(APIView):
    """Bonnes réponses d'un quiz, une fois réussi ou toutes les tentatives utilisées."""

    permission_classes = [IsAuthenticated]

    def get(self, request, course_id: int, test_id: int):
        result = services.get_test_correction(request.user.id, course_id, test_id)
        if isinstance(result, str):
            code, msg = {
                "NotEnrolled": (status.HTTP_403_FORBIDDEN, "Vous n'êtes pas inscrit à ce cours."),
                "TestNotInCourse": (status.HTTP_404_NOT_FOUND, "Ce quiz n'appartient pas à ce cours."),
                "CorrectionLocked": (
                    status.HTTP_403_FORBIDDEN,
                    "La correction est disponible une fois le quiz réussi ou toutes vos tentatives utilisées.",
                ),
            }[result]
            return Response({"detail": msg, "code": result}, status=code)
        return Response(result)


# --------------------------------------------------------------------------- #
# Certificates
# --------------------------------------------------------------------------- #
class CheckAndIssueCertificateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, course_id: int):
        # A certificate carries the holder's identity: the address must be confirmed.
        if not request.user.email_verified:
            return Response(
                {
                    "detail": "Confirmez d'abord votre adresse email (lien envoyé à "
                    "l'inscription) pour obtenir votre certificat.",
                    "code": "EmailNotVerified",
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        result = services.check_and_issue_certificate(request.user.id, course_id)
        if isinstance(result, str):
            mapping = {
                "EnrollmentNotFound": (
                    status.HTTP_404_NOT_FOUND,
                    "Vous n'êtes pas inscrit à ce cours.",
                ),
                "CourseNotFound": (
                    status.HTTP_404_NOT_FOUND,
                    "Cours introuvable.",
                ),
                "CertificateAlreadyIssued": (
                    status.HTTP_200_OK,
                    None,  # Return the existing cert below
                ),
                "NotAllLessonsCompleted": (
                    status.HTTP_400_BAD_REQUEST,
                    "Terminez toutes les leçons du cours pour obtenir le certificat.",
                ),
                "NotAllSectionsCompleted": (
                    status.HTTP_400_BAD_REQUEST,
                    "Réussissez tous les quiz du cours pour obtenir le certificat.",
                ),
                "CourseEmpty": (
                    status.HTTP_400_BAD_REQUEST,
                    "Ce cours ne contient encore aucune leçon : pas de certificat possible.",
                ),
                "CertificateCreationError": (
                    status.HTTP_500_INTERNAL_SERVER_ERROR,
                    "Le certificat n'a pas pu être créé. Réessayez dans un instant.",
                ),
            }
            if result == "CertificateAlreadyIssued":
                cert = services.get_certificate_for_course_by_user(
                    request.user.id, course_id
                )
                return Response(
                    CertificateDisplaySerializer(cert).data if cert else None
                )
            if result.startswith("PointsNotMet"):
                obtained, required = result.split(":", 1)[1].split("/")
                return Response(
                    {
                        "detail": "Il vous manque des points aux quiz pour obtenir le certificat : "
                        f"{services.format_points(obtained)}/{services.format_points(required)}.",
                        "code": "PointsNotMet",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            code, msg = mapping.get(
                result, (status.HTTP_400_BAD_REQUEST, "Le certificat n'a pas pu être délivré.")
            )
            return Response({"detail": msg, "code": result}, status=code)

        return Response(
            CertificateDisplaySerializer(result).data,
            status=status.HTTP_201_CREATED,
        )


class MyCourseCertificateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, course_id: int):
        if not Course.objects.filter(pk=course_id).exists():
            return Response(
                {"detail": "Cours introuvable."},
                status=status.HTTP_404_NOT_FOUND,
            )
        cert = services.get_certificate_for_course_by_user(request.user.id, course_id)
        if not cert:
            return Response(None)
        return Response(CertificateDisplaySerializer(cert).data)


class MyCertificatesView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        skip = _int_param(request, "skip", 0)
        limit = _int_param(request, "limit", 100)
        certs = services.get_certificates_for_user(request.user.id, skip, limit)
        return Response(CertificateDisplaySerializer(certs, many=True).data)


class IssueUserCourseCertificateView(APIView):
    """Admin-style endpoint: explicitly issue a certificate to a user for a course."""

    permission_classes = [
        IsAuthenticated,
        HasPermission.with_name("issue_certificate"),
    ]

    def post(self, request, course_id: int, user_id: int):
        if not Course.objects.filter(pk=course_id).exists():
            return Response(
                {"detail": "Cours introuvable."},
                status=status.HTTP_404_NOT_FOUND,
            )
        cert = services.create_certificate(user_id=user_id, course_id=course_id)
        if not cert:
            return Response(
                {"detail": "Le certificat n'a pas pu être créé."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(
            CertificateSerializer(cert).data, status=status.HTTP_201_CREATED
        )


class UserCertificatesView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, user_id: int):
        # Either viewing own certificates, or being admin
        if request.user.id != user_id and not _is_admin(request.user):
            raise PermissionDenied("Vous ne pouvez pas consulter ces certificats.")
        skip = _int_param(request, "skip", 0)
        limit = _int_param(request, "limit", 100)
        certs = services.get_certificates_for_user(user_id, skip, limit)
        return Response(CertificateDisplaySerializer(certs, many=True).data)


class CertificateDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, certificate_id: int):
        cert = services.get_certificate_by_id(certificate_id)
        # Hide other people's certificates behind a 404 as well.
        if not cert or (cert.user_id != request.user.id and not _is_admin(request.user)):
            return Response(
                {"detail": "Certificat introuvable."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(CertificateSerializer(cert).data)


class CertificatePdfView(APIView):
    """Le certificat en PDF (titulaire ou admin), avec lien et QR code de vérification."""

    permission_classes = [IsAuthenticated]

    def get(self, request, certificate_id: int):
        cert = services.get_certificate_by_id(certificate_id)
        if not cert or (cert.user_id != request.user.id and not _is_admin(request.user)):
            return Response(
                {"detail": "Certificat introuvable."},
                status=status.HTTP_404_NOT_FOUND,
            )
        content = render_certificate_pdf(cert)
        response = HttpResponse(content, content_type="application/pdf")
        filename = f"certificat-{cert.verification_code or cert.id}.pdf"
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        response["Cache-Control"] = "private, no-store"
        return response


class CertificateVerifyView(APIView):
    """Public: lets anyone (an employer, a school) check a certificate code."""

    authentication_classes: list = []
    permission_classes = [AllowAny]

    def get(self, request, code: str):
        cert = services.get_certificate_by_code(code)
        if not cert:
            return Response(
                {"detail": "Aucun certificat ne correspond à ce code."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(CertificateVerificationSerializer(cert).data)


class CertificateSettingsView(APIView):
    """Paramètres > Certificats : signataire imprimé sur les certificats.

    GET  /api/v1/settings/certificates
    PATCH /api/v1/settings/certificates  (administrateurs uniquement)
    """

    permission_classes = [IsAuthenticated, IsAdminRole]

    def get(self, request):
        return Response(CertificateSettingsSerializer(CertificateSettings.load()).data)

    def patch(self, request):
        current = CertificateSettings.load()
        serializer = CertificateSettingsSerializer(current, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        before = {"signatory_name": current.signatory_name, "signatory_title": current.signatory_title}
        for key, value in serializer.validated_data.items():
            setattr(current, key, value)
        current.updated_by = request.user
        current.save()
        after = {"signatory_name": current.signatory_name, "signatory_title": current.signatory_title}
        changes = {key: {"old": before[key], "new": after[key]} for key in after if before[key] != after[key]}
        if changes:
            record(request.user, AuditAction.CERTIFICATE_SETTINGS_UPDATED, target_type="settings",
                   target_id="certificates", target_label="Signataire des certificats", changes=changes)
        return Response(CertificateSettingsSerializer(current).data)

    put = patch
