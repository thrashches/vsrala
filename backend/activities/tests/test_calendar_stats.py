from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone as dj_timezone

from activities.calendar_stats import build_calendar
from activities.models import Activity, ActivityType
from activities.year_stats import available_years
from profiles.models import Profile
from workouts.models import PlannedWorkout


class CalendarStatsTests(TestCase):
    def setUp(self):
        self.profile = Profile.objects.create_user(
            email='calendar@example.com', password='secret123',
        )
        self.cycling, _ = ActivityType.objects.get_or_create(
            slug='road_cycling',
            defaults={'name': 'Шоссейный велосипед', 'sort_order': 10},
        )

    def test_build_calendar_groups_days_and_weeks(self):
        Activity.objects.create(
            profile=self.profile,
            title='Ride A',
            activity_type=self.cycling,
            started_at=datetime(2026, 3, 10, 10, 0, tzinfo=timezone.utc),
            distance=Decimal('40'),
            duration=timedelta(hours=2),
            elevation_gain=Decimal('200'),
        )
        Activity.objects.create(
            profile=self.profile,
            title='Ride B',
            activity_type=self.cycling,
            started_at=datetime(2026, 3, 10, 16, 0, tzinfo=timezone.utc),
            distance=Decimal('20'),
            duration=timedelta(hours=1),
            elevation_gain=Decimal('50'),
        )
        Activity.objects.create(
            profile=self.profile,
            title='Ride C',
            activity_type=self.cycling,
            started_at=datetime(2026, 4, 1, 9, 0, tzinfo=timezone.utc),
            distance=Decimal('10'),
            duration=timedelta(minutes=30),
            elevation_gain=Decimal('20'),
        )

        data = build_calendar(
            Activity.objects.filter(profile=self.profile),
            year=2026,
            today=datetime(2026, 6, 1, tzinfo=timezone.utc),
        )

        self.assertEqual(data['year'], 2026)
        self.assertIn(2026, data['years'])
        self.assertEqual(data['totals']['count'], 3)
        self.assertEqual(data['totals']['distance_display'], '70 км')

        march = data['months'][2]
        self.assertEqual(march['month'], 3)
        self.assertEqual(march['distance_display'], '60 км')
        self.assertEqual(march['duration_display'], '3:00:00')
        self.assertIn('2026-03-10', march['days'])
        self.assertEqual(len(march['days']['2026-03-10']), 2)
        self.assertEqual(march['days']['2026-03-10'][0]['title'], 'Ride A')
        self.assertEqual(march['days']['2026-03-10'][0]['duration_seconds'], 2 * 3600)
        self.assertEqual(
            march['days']['2026-03-10'][0]['activity_type']['slug'],
            'road_cycling',
        )
        self.assertEqual(march['planned_days'], {})

        april = data['months'][3]
        self.assertEqual(april['month'], 4)
        self.assertEqual(april['distance_display'], '10 км')
        self.assertEqual(len(april['days']['2026-04-01']), 1)

        week_starts = {w['week_start'] for w in data['weeks']}
        self.assertIn('2026-03-09', week_starts)
        week = next(w for w in data['weeks'] if w['week_start'] == '2026-03-09')
        self.assertEqual(week['duration_seconds'], 3 * 3600)
        self.assertEqual(week['duration_display'], '3:00:00')
        self.assertTrue(len(data['weeks']) >= 52)

    def test_build_calendar_includes_planned_days(self):
        Activity.objects.create(
            profile=self.profile,
            title='Ride A',
            activity_type=self.cycling,
            started_at=datetime(2026, 3, 10, 10, 0, tzinfo=timezone.utc),
            distance=Decimal('40'),
            duration=timedelta(hours=2),
            elevation_gain=Decimal('200'),
        )
        PlannedWorkout.objects.create(
            profile=self.profile,
            scheduled_on=date(2026, 3, 12),
            name='Tempo',
            duration_seconds=3600,
        )
        PlannedWorkout.objects.create(
            profile=self.profile,
            scheduled_on=date(2026, 3, 12),
            name='Z2',
            duration_seconds=5400,
            sort_order=1,
        )
        PlannedWorkout.objects.create(
            profile=self.profile,
            scheduled_on=date(2025, 12, 31),
            name='Old year',
            duration_seconds=1800,
        )

        data = build_calendar(
            Activity.objects.filter(profile=self.profile),
            year=2026,
            today=datetime(2026, 6, 1, tzinfo=timezone.utc),
            planned_qs=PlannedWorkout.objects.filter(profile=self.profile),
        )

        self.assertEqual(data['totals']['count'], 1)
        self.assertEqual(data['totals']['distance_display'], '40 км')
        march = data['months'][2]
        self.assertIn('2026-03-12', march['planned_days'])
        planned = march['planned_days']['2026-03-12']
        self.assertEqual(len(planned), 2)
        self.assertEqual(planned[0]['name'], 'Tempo')
        self.assertEqual(planned[0]['duration_seconds'], 3600)
        self.assertEqual(planned[0]['duration_display'], '1:00:00')
        self.assertEqual(planned[1]['name'], 'Z2')
        self.assertNotIn('2025-12-31', march['planned_days'])
        self.assertTrue(all('2025-12-31' not in m['planned_days'] for m in data['months']))

    def test_empty_current_year(self):
        current = dj_timezone.localdate().year
        data = build_calendar(
            Activity.objects.filter(profile=self.profile),
            year=None,
            today=dj_timezone.localdate(),
        )
        self.assertEqual(data['year'], current)
        self.assertIn(current, data['years'])
        self.assertEqual(data['totals']['count'], 0)
        self.assertEqual(len(data['months']), 12)
        self.assertTrue(all(m['days'] == {} for m in data['months']))
        self.assertTrue(all(m['planned_days'] == {} for m in data['months']))

    def test_build_calendar_uses_three_queries_with_planned(self):
        for month in range(1, 13):
            Activity.objects.create(
                profile=self.profile,
                title=f'Ride {month}',
                activity_type=self.cycling,
                started_at=datetime(2026, month, 5, 10, 0, tzinfo=timezone.utc),
                distance=Decimal('10'),
                duration=timedelta(hours=1),
            )
        PlannedWorkout.objects.create(
            profile=self.profile,
            scheduled_on=date(2026, 3, 12),
            name='Tempo',
            duration_seconds=3600,
        )
        qs = Activity.objects.filter(profile=self.profile)
        planned_qs = PlannedWorkout.objects.filter(profile=self.profile)
        with CaptureQueriesContext(connection) as ctx:
            build_calendar(
                qs,
                year=2026,
                today=datetime(2026, 6, 1, tzinfo=timezone.utc),
                planned_qs=planned_qs,
            )
        self.assertEqual(len(ctx), 3)

    def test_available_years_sql_omits_started_at_in_distinct(self):
        Activity.objects.create(
            profile=self.profile,
            title='Ride',
            activity_type=self.cycling,
            started_at=datetime(2026, 3, 1, 10, 0, tzinfo=timezone.utc),
            distance=Decimal('10'),
            duration=timedelta(hours=1),
        )
        qs = Activity.objects.filter(profile=self.profile)
        with CaptureQueriesContext(connection) as ctx:
            available_years(qs, today=datetime(2026, 6, 1, tzinfo=timezone.utc).date())
        self.assertEqual(len(ctx), 1)
        sql = ctx[0]['sql'].lower()
        self.assertIn('distinct', sql)
        # Default Meta.ordering must not force started_at into DISTINCT select list.
        self.assertNotIn('order by', sql)
