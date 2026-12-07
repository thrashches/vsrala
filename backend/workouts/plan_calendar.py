"""Build week-strip calendar payload for the training plan."""

from __future__ import annotations

from collections import defaultdict
from datetime import date as date_cls, datetime, timedelta
from decimal import Decimal
from typing import Optional, Union
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db.models import QuerySet
from django.utils import timezone

from activities.leaderboard import _format_distance, _format_duration
from activities.models import Activity
from workouts.models import PlannedWorkout


def _tz() -> ZoneInfo:
    return ZoneInfo(settings.TIME_ZONE)


def _as_date(value: Optional[Union[date_cls, datetime]] = None) -> date_cls:
    tz = _tz()
    if value is None:
        return timezone.now().astimezone(tz).date()
    if isinstance(value, datetime):
        return value.astimezone(tz).date()
    return value


def _monday_on_or_before(d: date_cls) -> date_cls:
    return d - timedelta(days=d.weekday())


def _duration_seconds(duration) -> int:
    if duration is None:
        return 0
    if hasattr(duration, 'total_seconds'):
        return int(duration.total_seconds())
    try:
        return int(duration)
    except (TypeError, ValueError):
        return 0


def _activity_brief(activity: Activity) -> dict:
    at = activity.activity_type
    distance = activity.distance or Decimal('0')
    duration_sec = _duration_seconds(activity.duration)
    tss = activity.tss
    return {
        'id': activity.pk,
        'title': activity.title or 'Тренировка',
        'distance_display': _format_distance(distance),
        'duration_display': _format_duration(duration_sec),
        'duration_seconds': duration_sec,
        'tss': float(tss) if tss is not None else None,
        'activity_type': (
            {'slug': at.slug or '', 'name': at.name}
            if at is not None
            else None
        ),
    }


def _planned_brief(item: PlannedWorkout) -> dict:
    at = item.activity_type
    load = item.planned_load
    return {
        'id': item.pk,
        'name': item.name,
        'scheduled_on': item.scheduled_on.isoformat(),
        'duration_seconds': item.duration_seconds or 0,
        'duration_display': _format_duration(item.duration_seconds or 0),
        'planned_load': float(load) if load is not None else None,
        'sort_order': item.sort_order,
        'source_workout_id': item.source_workout_id,
        'activity_type': (
            {'id': at.pk, 'slug': at.slug or '', 'name': at.name}
            if at is not None
            else None
        ),
        'description': item.description,
        'workout_doc': item.workout_doc or {},
    }


def build_plan_calendar(
    profile,
    date_from: date_cls,
    date_to: date_cls,
    *,
    today: Optional[Union[date_cls, datetime]] = None,
) -> dict:
    """Return weeks from Monday of date_from through Sunday of date_to."""
    if date_to < date_from:
        raise ValueError('date_to must be >= date_from')

    today_date = _as_date(today)
    week_start = _monday_on_or_before(date_from)
    week_end_limit = _monday_on_or_before(date_to) + timedelta(days=6)

    planned_qs: QuerySet = (
        PlannedWorkout.objects.filter(
            profile=profile,
            scheduled_on__gte=week_start,
            scheduled_on__lte=week_end_limit,
        )
        .select_related('activity_type', 'source_workout')
        .order_by('scheduled_on', 'sort_order', 'pk')
    )

    tz = _tz()
    start_dt = datetime.combine(week_start, datetime.min.time(), tzinfo=tz)
    end_dt = datetime.combine(week_end_limit + timedelta(days=1), datetime.min.time(), tzinfo=tz)
    activities_qs = (
        Activity.objects.filter(
            profile=profile,
            started_at__gte=start_dt,
            started_at__lt=end_dt,
        )
        .select_related('activity_type')
        .order_by('started_at')
    )

    planned_by_day: dict[str, list] = defaultdict(list)
    for item in planned_qs:
        planned_by_day[item.scheduled_on.isoformat()].append(_planned_brief(item))

    activities_by_day: dict[str, list] = defaultdict(list)
    for activity in activities_qs:
        local_day = activity.started_at.astimezone(tz).date().isoformat()
        activities_by_day[local_day].append(_activity_brief(activity))

    weeks: list[dict] = []
    cursor = week_start
    while cursor <= week_end_limit:
        days: dict[str, dict] = {}
        planned_duration = 0
        planned_load = Decimal('0')
        has_planned_load = False
        actual_duration = 0
        actual_load = Decimal('0')
        has_actual_load = False

        for offset in range(7):
            day = cursor + timedelta(days=offset)
            key = day.isoformat()
            day_planned = planned_by_day.get(key, [])
            day_activities = activities_by_day.get(key, [])
            days[key] = {
                'planned': day_planned,
                'activities': day_activities,
            }
            for p in day_planned:
                planned_duration += int(p.get('duration_seconds') or 0)
                if p.get('planned_load') is not None:
                    has_planned_load = True
                    planned_load += Decimal(str(p['planned_load']))
            for a in day_activities:
                actual_duration += int(a.get('duration_seconds') or 0)
                if a.get('tss') is not None:
                    has_actual_load = True
                    actual_load += Decimal(str(a['tss']))

        iso = cursor.isocalendar()
        weeks.append({
            'week_start': cursor.isoformat(),
            'week_end': (cursor + timedelta(days=6)).isoformat(),
            'week_number': iso.week,
            'iso_year': iso.year,
            'planned': {
                'duration_seconds': planned_duration,
                'load': float(planned_load) if has_planned_load else None,
            },
            'actual': {
                'duration_seconds': actual_duration,
                'load': float(actual_load) if has_actual_load else None,
            },
            'days': days,
        })
        cursor += timedelta(days=7)

    return {
        'from': week_start.isoformat(),
        'to': week_end_limit.isoformat(),
        'today': today_date.isoformat(),
        'weeks': weeks,
    }
