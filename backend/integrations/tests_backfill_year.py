from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase

from activities.models import Activity
from integrations.backfill_year import jobs_for_profile, run_job_step
from integrations.models import GarminConnection, IntervalsConnection
from integrations.tasks import enqueue_gentle_year_sync_for_profiles
from profiles.models import Profile


class GentleYearBackfillTests(TestCase):
    def setUp(self):
        self.profile = Profile.objects.create_user(
            email='backfill@example.com', password='secret123',
        )

    def test_jobs_for_profile_includes_active_sources(self):
        IntervalsConnection.objects.create(
            profile=self.profile,
            api_key='iv-key',
            athlete_id='1',
            is_active=True,
        )
        GarminConnection.objects.create(
            profile=self.profile,
            api_key='g-key',
            is_active=True,
        )
        jobs = jobs_for_profile(self.profile.pk, year=2026)
        self.assertEqual([j['source'] for j in jobs], ['intervals', 'garmin'])
        self.assertTrue(all(j['cursor'].startswith('2026-01-01') for j in jobs))

    def test_jobs_skip_inactive(self):
        IntervalsConnection.objects.create(
            profile=self.profile,
            api_key='',
            is_active=False,
        )
        self.assertEqual(jobs_for_profile(self.profile.pk), [])

    @patch('integrations.backfill_year.IntervalsClient')
    @patch('integrations.sync.import_remote_activity')
    @patch('integrations.sync.try_link_without_download', return_value=None)
    def test_intervals_step_respects_import_limit_and_preserves_cursors(
        self, _link, mock_import, mock_client_cls,
    ):
        connection = IntervalsConnection.objects.create(
            profile=self.profile,
            api_key='iv-key',
            athlete_id='1',
            is_active=True,
            initial_sync_done=True,
            last_synced_at=datetime(2026, 6, 1, 12, 0, tzinfo=timezone.utc),
        )
        remotes = [{'id': str(i), 'name': f'A{i}'} for i in range(1, 6)]
        mock_client_cls.return_value.list_activities.return_value = remotes

        created_flags = []

        def _import(_conn, _client, remote, *, skip_enrichment=False):
            activity = Activity(
                pk=int(remote['id']),
                profile=self.profile,
                started_at=datetime(2026, 2, 1, 10, 0, tzinfo=timezone.utc),
                distance=Decimal('10'),
                duration=timedelta(hours=1),
            )
            activity._was_created = True
            created_flags.append(skip_enrichment)
            return activity

        mock_import.side_effect = _import

        job = {
            'source': 'intervals',
            'connection_id': connection.pk,
            'profile_id': self.profile.pk,
            'cursor': '2026-01-01',
        }
        result = run_job_step(job, year=2026, import_limit=2, skip_enrichment=True)
        self.assertTrue(result['ok'])
        self.assertEqual(result['imported'], 2)
        self.assertFalse(result['done'])
        self.assertIsNotNone(result['next_job'])
        self.assertEqual(mock_import.call_count, 2)
        self.assertTrue(all(created_flags))

        connection.refresh_from_db()
        self.assertTrue(connection.initial_sync_done)
        self.assertEqual(
            connection.last_synced_at,
            datetime(2026, 6, 1, 12, 0, tzinfo=timezone.utc),
        )

    @patch('integrations.tasks.gentle_year_sync_step.delay')
    def test_enqueue_for_profiles(self, mock_delay):
        IntervalsConnection.objects.create(
            profile=self.profile,
            api_key='iv-key',
            athlete_id='1',
            is_active=True,
        )
        result = enqueue_gentle_year_sync_for_profiles([self.profile.pk], year=2026)
        self.assertTrue(result['enqueued'])
        self.assertEqual(result['jobs'], 1)
        mock_delay.assert_called_once()
        args, kwargs = mock_delay.call_args
        self.assertEqual(args[0][0]['source'], 'intervals')
        self.assertEqual(args[1], 0)
        self.assertEqual(kwargs['import_limit'], 3)
        self.assertTrue(kwargs['skip_enrichment'])

    @patch('integrations.tasks.gentle_year_sync_step.delay')
    def test_enqueue_empty(self, mock_delay):
        result = enqueue_gentle_year_sync_for_profiles([self.profile.pk])
        self.assertFalse(result['enqueued'])
        mock_delay.assert_not_called()
