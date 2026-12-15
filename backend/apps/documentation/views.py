"""/api/v1/documentation : code d'accès, chapitres et captures.

Aucune connexion au site n'est demandée : seul compte le code (et le
laissez-passer qu'il donne, envoyé dans le paramètre ?t=, texte comme images :
le serveur frontal de l'hébergeur ne transmet pas les en-têtes personnalisés).
"""
from __future__ import annotations

from datetime import datetime, timezone

from django.http import FileResponse
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.throttle import client_ip

from . import services

LOCKED = {"detail": "Code d'accès requis.", "code": "documentation_locked"}
CLOSED = {"detail": "La documentation n'est pas disponible pour le moment.", "code": "documentation_closed"}


class _Public(APIView):
    # Pas d'authentification du site : une session expirée ne doit pas gêner la lecture.
    authentication_classes: list = []
    permission_classes = [AllowAny]


class DocumentationAccessView(_Public):
    def post(self, request):
        if not services.is_open():
            return Response(CLOSED, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        ip = client_ip(request)
        wait = services.retry_after(ip)
        if wait:
            minutes = max(1, round(wait / 60))
            return Response(
                {"detail": f"Trop d'essais. Réessayez dans {minutes} minute{'s' if minutes > 1 else ''}."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
                headers={"Retry-After": str(wait)},
            )
        code = request.data.get("code") if hasattr(request.data, "get") else None
        if not isinstance(code, str) or not services.code_is_valid(code):
            services.record_failure(ip)
            return Response({"detail": "Code d'accès incorrect."}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"token": services.issue_pass(), "expires_in": services.PASS_MAX_AGE_SECONDS})


class DocumentationView(_Public):
    def get(self, request):
        if not services.is_open():
            return Response(CLOSED, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        if not services.pass_is_valid(request.query_params.get("t")):
            return Response(LOCKED, status=status.HTTP_403_FORBIDDEN)
        updated = services.last_update()
        return Response(
            {
                "chapters": services.chapters(),
                "captures": services.capture_sizes(),
                "updated_at": datetime.fromtimestamp(updated, tz=timezone.utc).isoformat() if updated else None,
            },
            headers={"Cache-Control": "no-store"},
        )


class DocumentationCaptureView(_Public):
    def get(self, request, name: str):
        if not services.pass_is_valid(request.query_params.get("t")):
            return Response(LOCKED, status=status.HTTP_403_FORBIDDEN)
        found = services.capture(name)
        if not found:
            return Response({"detail": "Capture introuvable."}, status=status.HTTP_404_NOT_FOUND)
        path, content_type = found
        response = FileResponse(path.open("rb"), content_type=content_type)
        response["Cache-Control"] = "private, max-age=43200"
        return response
