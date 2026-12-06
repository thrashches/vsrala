import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from activities.models import Activity
from profiles.models import Profile


class ProtectedMediaTests(TestCase):
    def setUp(self):
        self._tmpdir = tempfile.mkdtemp(prefix='vsrala_media_')
        self.media_root = Path(self._tmpdir)
        self.settings_override = override_settings(MEDIA_ROOT=self._tmpdir)
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)
        self.addCleanup(lambda: shutil.rmtree(self._tmpdir, ignore_errors=True))

        self.client = APIClient()
        self.owner = Profile.objects.create_user(
            email='owner@media.example', password='secret123',
        )
        self.other = Profile.objects.create_user(
            email='other@media.example', password='secret123',
        )
        self.token = Token.objects.create(user=self.owner)

        preview = self.media_root / 'activity_maps' / 'map.png'
        preview.parent.mkdir(parents=True, exist_ok=True)
        preview.write_bytes(b'\x89PNG\r\n\x1a\npreview')

        self.activity = Activity.objects.create(
            profile=self.owner,
            title='Ride',
            distance=10,
            started_at=datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc),
        )
        self.activity.track_file.save(
            'ride.fit', ContentFile(b'FITDATA'), save=True,
        )

    def test_anonymous_denied(self):
        response = self.client.get('/media/activity_maps/map.png')
        self.assertEqual(response.status_code, 401)

    def test_authenticated_can_read_preview(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token.key}')
        response = self.client.get('/media/activity_maps/map.png')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(b''.join(response.streaming_content), b'\x89PNG\r\n\x1a\npreview')

    def test_session_can_read_preview_after_login(self):
        session_client = APIClient()
        login = session_client.post('/api/auth/token/', {
            'email': 'owner@media.example',
            'password': 'secret123',
        }, format='json')
        self.assertEqual(login.status_code, 200)
        response = session_client.get('/media/activity_maps/map.png')
        self.assertEqual(response.status_code, 200)

    def test_ensure_session_from_token(self):
        session_client = APIClient()
        session_client.credentials(HTTP_AUTHORIZATION=f'Token {self.token.key}')
        ensure = session_client.post('/api/auth/session/')
        self.assertEqual(ensure.status_code, 204)
        session_client.credentials()
        response = session_client.get('/media/activity_maps/map.png')
        self.assertEqual(response.status_code, 200)

    def test_track_file_owner_only(self):
        path = self.activity.track_file.name
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token.key}')
        ok = self.client.get(f'/media/{path}')
        self.assertEqual(ok.status_code, 200)

        other_token = Token.objects.create(user=self.other)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {other_token.key}')
        denied = self.client.get(f'/media/{path}')
        self.assertEqual(denied.status_code, 404)

    def test_path_traversal_blocked(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token.key}')
        response = self.client.get('/media/../manage.py')
        self.assertIn(response.status_code, (404, 400))

    @override_settings(MEDIA_X_ACCEL_REDIRECT=True, MEDIA_X_ACCEL_REDIRECT_PREFIX='/internal_media/')
    def test_x_accel_redirect_header(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token.key}')
        response = self.client.get('/media/activity_maps/map.png')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['X-Accel-Redirect'], '/internal_media/activity_maps/map.png')
        self.assertEqual(response.content, b'')
