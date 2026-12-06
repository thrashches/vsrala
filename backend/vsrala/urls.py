"""vsrala URL Configuration."""
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)

from vsrala.media_views import ProtectedMediaView

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/schema/', SpectacularAPIView.as_view(), name='api_schema'),
    path(
        'api/docs/',
        SpectacularSwaggerView.as_view(url_name='api_schema'),
        name='api_swagger',
    ),
    path(
        'api/redoc/',
        SpectacularRedocView.as_view(url_name='api_schema'),
        name='api_redoc',
    ),
    path('api/', include('api.urls')),
    path('media/<path:path>', ProtectedMediaView.as_view(), name='protected_media'),
]

# Legacy Django templates UI. Disabled in Docker (nginx serves React SPA).
# Keep enabled by default for local tests that reverse('webinterface:...').
if getattr(settings, 'ENABLE_LEGACY_UI', True):
    urlpatterns += [
        path('', include('webinterface.urls', namespace='webinterface')),
    ]
