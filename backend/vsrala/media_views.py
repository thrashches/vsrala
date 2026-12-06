"""Serve MEDIA_ROOT files only to authenticated users."""

from __future__ import annotations

import mimetypes
from pathlib import Path

from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from activities.models import Activity
from routes.models import Route


def _resolve_media_path(relative_path: str) -> Path:
    relative_path = relative_path.lstrip('/')
    if not relative_path or relative_path.endswith('/'):
        raise Http404()
    root = Path(settings.MEDIA_ROOT).resolve()
    candidate = (root / relative_path).resolve()
    if not candidate.is_relative_to(root) or not candidate.is_file():
        raise Http404()
    return candidate


def _assert_sensitive_access(user, relative_path: str) -> None:
    """Raw track/GPX files are owner-only even among logged-in users."""
    if relative_path.startswith('activities/'):
        activity = (
            Activity.objects.filter(track_file=relative_path)
            .only('profile_id')
            .first()
        )
        if activity is None or activity.profile_id != user.pk:
            raise Http404()
        return

    if relative_path.startswith('routes/'):
        route = (
            Route.objects.filter(source_gpx=relative_path)
            .only('profile_id')
            .first()
        )
        if route is None or route.profile_id != user.pk:
            raise Http404()


def _content_type_for(file_path: Path) -> str:
    content_type, _ = mimetypes.guess_type(str(file_path))
    return content_type or 'application/octet-stream'


class ProtectedMediaView(APIView):
    authentication_classes = [TokenAuthentication, SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, path: str):
        relative_path = path.lstrip('/')
        _assert_sensitive_access(request.user, relative_path)
        file_path = _resolve_media_path(relative_path)
        content_type = _content_type_for(file_path)

        if settings.MEDIA_X_ACCEL_REDIRECT:
            prefix = settings.MEDIA_X_ACCEL_REDIRECT_PREFIX
            if not prefix.endswith('/'):
                prefix = f'{prefix}/'
            response = HttpResponse(content_type=content_type)
            response['X-Accel-Redirect'] = f'{prefix}{relative_path}'
            return response

        return FileResponse(
            file_path.open('rb'),
            as_attachment=False,
            filename=file_path.name,
            content_type=content_type,
        )
