"""Public figures shown on the home page (counts only, no personal data)."""
from __future__ import annotations

from django.core.cache import cache
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import User

CACHE_KEY = "public-stats"
# Courte : les chiffres suivent vite le catalogue (un cours publié ou retiré).
CACHE_SECONDS = 60


def compute_public_stats() -> dict:
    from apps.courses.models import Course, CourseStatus
    from apps.enrollments.models import Certificate

    students = User.objects.filter(role__name="student", is_active=True)
    return {
        "courses": Course.objects.filter(status=CourseStatus.PUBLISHED).count(),
        "professors": User.objects.filter(role__name="professor", is_active=True).count(),
        "students": students.count(),
        "certificates": Certificate.objects.count(),
        "countries": (
            students.exclude(country__isnull=True).exclude(country="")
            .values("country").distinct().count()
        ),
    }


class PublicStatsView(APIView):
    """`GET /api/v1/stats` — published courses, professors, students, certificates, countries."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def get(self, request):
        stats = cache.get(CACHE_KEY)
        if stats is None:
            stats = compute_public_stats()
            cache.set(CACHE_KEY, stats, CACHE_SECONDS)
        return Response(stats)
