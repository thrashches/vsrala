from datetime import date
from unittest.mock import MagicMock, patch

from django.test import TestCase, override_settings
from rest_framework import status
from rest_framework.test import APIClient

from integrations.models import IntervalsConnection
from profiles.models import Profile


@override_settings(CELERY_TASK_ALWAYS_EAGER=True, CELERY_TASK_EAGER_PROPAGATES=True)
class PlanIntervalsSyncAsyncApiTests(TestCase):
    def setUp(self):
        self.profile = Profile.objects.create_user(
            email='plan-sync@example.com',
            password='pass12345',
        )
        IntervalsConnection.objects.create(
            profile=self.profile,
            api_key='test-key',
            athlete_id='0',
            is_active=True,
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.profile)

    @patch('workouts.tasks.release_plan_sync_lock')
    @patch('workouts.tasks.sync_planned_with_intervals')
    @patch('workouts.plan_sync_lock.acquire_plan_sync_lock', return_value=True)
    @patch('workouts.plan_sync_lock.get_active_plan_sync_task_id', return_value=None)
    def test_post_queues_task(self, _active, _acquire, sync_fn, _task_release):
        sync_fn.return_value = {
            'from': '2026-12-01',
            'to': '2026-12-31',
            'pull': {'created': 1, 'updated': 0, 'skipped': 0, 'deduped': 0},
            'push': {'pushed': 0, 'updated': 0, 'created': 0, 'linked': 0, 'skipped_foreign': 0},
        }
        response = self.client.post(
            '/api/plan/sync-intervals/',
            {'from': '2026-12-01', 'to': '2026-12-31'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED)
        self.assertIn('task_id', response.data)
        self.assertEqual(response.data['status'], 'queued')
        sync_fn.assert_called_once()
        kwargs = sync_fn.call_args.kwargs
        self.assertEqual(kwargs['date_from'], date(2026, 12, 1))
        self.assertEqual(kwargs['date_to'], date(2026, 12, 31))

    @patch('workouts.plan_sync_lock.get_active_plan_sync_task_id', return_value='existing-task')
    def test_post_conflict_when_already_running(self, _active):
        response = self.client.post(
            '/api/plan/sync-intervals/',
            {'from': '2026-12-01', 'to': '2026-12-31'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.data['task_id'], 'existing-task')
        self.assertEqual(response.data['status'], 'running')

    @patch('workouts.plan_sync_lock.plan_sync_task_owner', return_value=None)
    def test_status_unknown_task_is_404(self, _owner):
        response = self.client.get('/api/plan/sync-intervals/missing-task/')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    @patch('celery.result.AsyncResult')
    @patch('workouts.plan_sync_lock.plan_sync_task_owner')
    def test_status_success(self, owner_fn, async_cls):
        owner_fn.return_value = self.profile.pk
        async_cls.return_value = MagicMock(
            state='SUCCESS',
            result={
                'ok': True,
                'from': '2026-12-01',
                'to': '2026-12-31',
                'pull': {'created': 2, 'updated': 1, 'skipped': 0, 'deduped': 0},
                'push': {
                    'pushed': 1,
                    'updated': 1,
                    'created': 0,
                    'linked': 0,
                    'skipped_foreign': 0,
                },
            },
        )
        response = self.client.get('/api/plan/sync-intervals/task-1/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['status'], 'success')
        self.assertEqual(response.data['result']['pull']['created'], 2)

    @patch('celery.result.AsyncResult')
    @patch('workouts.plan_sync_lock.plan_sync_task_owner')
    def test_status_foreign_owner_is_404(self, owner_fn, async_cls):
        owner_fn.return_value = self.profile.pk + 999
        async_cls.return_value = MagicMock(state='SUCCESS', result={'ok': True})
        response = self.client.get('/api/plan/sync-intervals/task-1/')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
