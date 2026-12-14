"""
Moderation of every course by the administration (admins and super admins).

    GET    /api/v1/admin/courses?search=&status=&instructor=   all courses, with their students
    GET    /api/v1/admin/courses/options                       statuses and possible instructors
    PATCH  /api/v1/admin/courses/<id>   {status?, instructor_id?}  change status / reassign
    DELETE /api/v1/admin/courses/<id>                          same rule as the instructor's
                                                               deletion (no students, payments
                                                               or certificates)

Every change made here is written to the audit log.
"""
from __future__ import annotations

from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.audit.models import AuditAction
from apps.audit.services import record
from apps.permissions.permissions import IsAdminRole

from . import services as course_services
from .models import Course, CourseStatus

# Roles that may be given a course.
INSTRUCTOR_ROLES = ("professor", "admin", "super_admin")


def _instructor_payload(user) -> dict | None:
    if user is None:
        return None
    role = getattr(user, "role", None)
    return {
        "id": user.id,
        "name": user.name or user.email,
        "email": user.email,
        "role": role.name if role else None,
    }


class AdminCourseSerializer(serializers.ModelSerializer):
    instructor = serializers.SerializerMethodField()
    students_count = serializers.IntegerField(read_only=True)
    revenue = serializers.FloatField(read_only=True)

    class Meta:
        model = Course
        fields = (
            "id", "title", "image_url", "category", "level", "price", "is_free", "status",
            "instructor", "students_count", "revenue", "created_at", "updated_at",
        )
        read_only_fields = fields

    def get_instructor(self, obj) -> dict | None:
        return _instructor_payload(obj.instructor)


class AdminCourseUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=CourseStatus.choices, required=False,
        error_messages={"invalid_choice": "Statut inconnu."},
    )
    instructor_id = serializers.IntegerField(
        required=False, error_messages={"invalid": "Formateur invalide."},
    )

    def validate_instructor_id(self, value):
        user = (
            User.objects.select_related("role")
            .filter(pk=value, is_active=True, role__name__in=INSTRUCTOR_ROLES)
            .first()
        )
        if not user:
            raise serializers.ValidationError(
                "Choisissez un formateur actif (professeur ou administrateur)."
            )
        return user

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError("Indiquez le nouveau statut ou le nouveau formateur.")
        return attrs


def _admin_queryset():
    qs = Course.objects.select_related("instructor", "instructor__role")
    return course_services.with_instructor_metrics(qs).order_by("-created_at")


class _AdminCourseView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]


class AdminCourseListView(_AdminCourseView):
    def get(self, request):
        qs = _admin_queryset()
        status_filter = request.query_params.get("status")
        if status_filter:
            qs = qs.filter(status=status_filter)
        instructor = request.query_params.get("instructor")
        if instructor and instructor.isdigit():
            qs = qs.filter(instructor_id=int(instructor))
        search = (request.query_params.get("search") or request.query_params.get("q") or "").strip()
        if search:
            qs = qs.filter(
                Q(title__icontains=search)
                | Q(category__icontains=search)
                | Q(instructor__name__icontains=search)
                | Q(instructor__email__icontains=search)
            )
        return Response(AdminCourseSerializer(qs, many=True).data)


class AdminCourseOptionsView(_AdminCourseView):
    """What the moderation screen needs for its selects."""

    def get(self, request):
        instructors = (
            User.objects.select_related("role")
            .filter(is_active=True, role__name__in=INSTRUCTOR_ROLES)
            .order_by("name", "email")
        )
        return Response({
            "statuses": [value for value, _ in CourseStatus.choices],
            "instructors": [_instructor_payload(u) for u in instructors],
        })


class AdminCourseDetailView(_AdminCourseView):
    def patch(self, request, pk: int):
        course = get_object_or_404(Course.objects.select_related("instructor"), pk=pk)
        serializer = AdminCourseUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        new_status = data.get("status")
        if new_status and new_status != course.status:
            if new_status == CourseStatus.PUBLISHED:
                error = course_services.publish_error(course)
                if error:
                    return Response({"detail": error}, status=status.HTTP_400_BAD_REQUEST)
            old_status = course.status
            course.status = new_status
            course.save(update_fields=["status", "updated_at"])
            record(request.user, AuditAction.COURSE_STATUS_CHANGED, target_type="course",
                   target_id=course.id, target_label=course.title, old=old_status, new=new_status)

        new_instructor = data.get("instructor_id")
        if new_instructor and new_instructor.id != course.instructor_id:
            old_email = getattr(course.instructor, "email", "")
            course.instructor = new_instructor
            course.save(update_fields=["instructor", "updated_at"])
            record(request.user, AuditAction.COURSE_REASSIGNED, target_type="course",
                   target_id=course.id, target_label=course.title,
                   old=old_email, new=new_instructor.email)

        return Response(AdminCourseSerializer(_admin_queryset().get(pk=course.pk)).data)

    def delete(self, request, pk: int):
        course = get_object_or_404(Course.objects.select_related("instructor"), pk=pk)
        error = course_services.delete_error(course)
        if error:
            return Response({"detail": error}, status=status.HTTP_409_CONFLICT)
        record(request.user, AuditAction.COURSE_DELETED, target_type="course",
               target_id=course.id, target_label=course.title,
               instructor=getattr(course.instructor, "email", ""))
        course.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
