from datetime import date
from unittest.mock import MagicMock, patch

from django.test import TestCase

from integrations.intervals_client import IntervalsApiError
from integrations.models import IntervalsConnection
from profiles.models import Profile
from workouts.intervals_plan_sync import (
    pull_planned_from_intervals,
    push_planned_to_intervals,
    sync_planned_with_intervals,
)
from workouts.models import PlannedWorkout


class IntervalsPlanSyncTests(TestCase):
    def setUp(self):
        self.profile = Profile.objects.create_user(
            email='sync@example.com',
            password='pass12345',
        )
        IntervalsConnection.objects.create(
            profile=self.profile,
            api_key='test-key',
            athlete_id='0',
            is_active=True,
        )

    @patch('workouts.intervals_plan_sync.IntervalsClient')
    def test_pull_creates_planned(self, client_cls):
        client = MagicMock()
        client_cls.return_value = client
        client.list_events.return_value = [
            {
                'id': 991,
                'category': 'WORKOUT',
                'name': 'Z2 Endurance',
                'start_date_local': '2026-12-10T00:00:00',
                'description': 'Warmup\n- 10m 60%\n\nEndurance\n- 60m 65%\n',
            }
        ]

        result = pull_planned_from_intervals(
            self.profile,
            date_from=date(2026, 12, 1),
            date_to=date(2026, 12, 31),
            ftp=250,
        )
        self.assertEqual(result['created'], 1)
        item = PlannedWorkout.objects.get(profile=self.profile)
        self.assertEqual(item.intervals_event_id, 991)
        self.assertEqual(item.name, 'Z2 Endurance')
        self.assertEqual(item.scheduled_on, date(2026, 12, 10))
        self.assertGreater(item.duration_seconds, 0)

    @patch('workouts.intervals_plan_sync.IntervalsClient')
    def test_pull_links_same_day_same_name_instead_of_duplicate(self, client_cls):
        client = MagicMock()
        client_cls.return_value = client
        local = PlannedWorkout.objects.create(
            profile=self.profile,
            scheduled_on=date(2026, 12, 10),
            name='Z2 Endurance',
            description='- 1h 65%',
            duration_seconds=3600,
        )
        client.list_events.return_value = [
            {
                'id': 991,
                'category': 'WORKOUT',
                'name': 'Z2 Endurance',
                'start_date_local': '2026-12-10T00:00:00',
                'description': '- 1h 65%\n',
            }
        ]

        result = pull_planned_from_intervals(
            self.profile,
            date_from=date(2026, 12, 1),
            date_to=date(2026, 12, 31),
        )
        self.assertEqual(result['created'], 0)
        self.assertEqual(result['updated'], 1)
        self.assertEqual(PlannedWorkout.objects.filter(profile=self.profile).count(), 1)
        local.refresh_from_db()
        self.assertEqual(local.intervals_event_id, 991)

    @patch('workouts.intervals_plan_sync.IntervalsClient')
    def test_push_updates_linked_and_creates_only_new(self, client_cls):
        client = MagicMock()
        client_cls.return_value = client
        linked = PlannedWorkout.objects.create(
            profile=self.profile,
            scheduled_on=date(2026, 12, 12),
            name='Linked',
            description='- 30m 70%',
            duration_seconds=1800,
            intervals_event_id=777,
        )
        fresh = PlannedWorkout.objects.create(
            profile=self.profile,
            scheduled_on=date(2026, 12, 13),
            name='Fresh',
            description='- 20m 60%',
            duration_seconds=1200,
        )
        client.list_events.return_value = [
            {
                'id': 777,
                'category': 'WORKOUT',
                'external_id': f'vsrala-planned-{linked.pk}',
            }
        ]
        client.update_event.return_value = {'id': 777}
        client.upsert_events.return_value = [
            {'id': 888, 'external_id': f'vsrala-planned-{fresh.pk}'},
        ]

        result = push_planned_to_intervals(
            self.profile,
            date_from=date(2026, 12, 1),
            date_to=date(2026, 12, 31),
        )
        self.assertEqual(result['updated'], 1)
        self.assertEqual(result['created'], 1)
        client.update_event.assert_called_once()
        self.assertEqual(client.update_event.call_args[0][0], 777)
        update_payload = client.update_event.call_args[0][1]
        self.assertNotIn('external_id', update_payload)
        client.upsert_events.assert_called_once()
        payload = client.upsert_events.call_args[0][0]
        self.assertEqual(len(payload), 1)
        self.assertEqual(payload[0]['external_id'], f'vsrala-planned-{fresh.pk}')
        fresh.refresh_from_db()
        self.assertEqual(fresh.intervals_event_id, 888)
        linked.refresh_from_db()
        self.assertEqual(linked.intervals_event_id, 777)

    @patch('workouts.intervals_plan_sync.IntervalsClient')
    def test_push_skips_foreign_owned_events(self, client_cls):
        client = MagicMock()
        client_cls.return_value = client
        PlannedWorkout.objects.create(
            profile=self.profile,
            scheduled_on=date(2026, 12, 5),
            name='Вело: длительная [TriCoo]',
            description='- 2h 65%',
            duration_seconds=7200,
            intervals_event_id=164329227,
        )
        client.list_events.return_value = [
            {
                'id': 164329227,
                'category': 'WORKOUT',
                'external_id': 'tricoo:a8b126f07d51a9fefb1f8a55c9fffad2',
            }
        ]

        result = push_planned_to_intervals(
            self.profile,
            date_from=date(2026, 12, 1),
            date_to=date(2026, 12, 31),
        )
        self.assertEqual(result['updated'], 0)
        self.assertEqual(result['created'], 0)
        self.assertEqual(result['skipped_foreign'], 1)
        client.update_event.assert_not_called()
        client.upsert_events.assert_not_called()

    @patch('workouts.intervals_plan_sync.IntervalsClient')
    def test_sync_does_not_recreate_pulled_events(self, client_cls):
        client = MagicMock()
        client_cls.return_value = client
        client.list_events.return_value = [
            {
                'id': 42,
                'category': 'WORKOUT',
                'name': 'From Intervals',
                'start_date_local': '2026-12-15T00:00:00',
                'description': '- 45m 65%\n',
            }
        ]
        client.update_event.return_value = {'id': 42}

        result = sync_planned_with_intervals(
            self.profile,
            date_from=date(2026, 12, 1),
            date_to=date(2026, 12, 31),
            ftp=250,
        )
        self.assertEqual(result['pull']['created'], 1)
        self.assertEqual(result['push']['updated'], 1)
        self.assertEqual(result['push']['created'], 0)
        client.upsert_events.assert_not_called()
        client.update_event.assert_called_once()
        self.assertEqual(PlannedWorkout.objects.filter(profile=self.profile).count(), 1)

    @patch('workouts.intervals_plan_sync.IntervalsClient')
    def test_push_recreates_when_remote_missing(self, client_cls):
        client = MagicMock()
        client_cls.return_value = client
        item = PlannedWorkout.objects.create(
            profile=self.profile,
            scheduled_on=date(2026, 12, 12),
            name='Gone remote',
            description='- 10m 60%',
            duration_seconds=600,
            intervals_event_id=123,
        )
        client.list_events.return_value = []
        client.update_event.side_effect = IntervalsApiError('missing', status_code=404)
        client.upsert_events.return_value = [
            {'id': 999, 'external_id': f'vsrala-planned-{item.pk}'},
        ]

        result = push_planned_to_intervals(
            self.profile,
            date_from=date(2026, 12, 1),
            date_to=date(2026, 12, 31),
        )
        self.assertEqual(result['created'], 1)
        item.refresh_from_db()
        self.assertEqual(item.intervals_event_id, 999)
