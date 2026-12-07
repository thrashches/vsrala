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
from activities.year_stats import available_years, year_bounds


def _tz() -> ZoneInfo:
    return ZoneInfo(settings.TIME_ZONE)


def _today(today: Optional[Union[date_cls, datetime]] = None) -> date_cls:
    tz = _tz()
    if today is None:
        return timezone.now().astimezone(tz).date()
    if isinstance(today, datetime):
        return today.astimezone(tz).date()
    return today


def _format_elevation(meters) -> str:
    value = Decimal(meters or 0).quantize(Decimal('0.1'))
    text = f'{value:f}'.rstrip('0').rstrip('.')
    return f'{text} м'


def _duration_seconds(duration) -> int:
    if duration is None:
        return 0
    if hasattr(duration, 'total_seconds'):
        return int(duration.total_seconds())
    try:
        return int(duration)
    except (TypeError, ValueError):
        return 0


def _monday_on_or_before(d: date_cls) -> date_cls:
    return d - timedelta(days=d.weekday())


def _activity_brief(activity) -> dict:
    at = activity.activity_type
    distance = activity.distance or Decimal('0')
    duration_sec = _duration_seconds(activity.duration)
    return {
        'id': activity.pk,
        'title': activity.title or 'Тренировка',
        'distance_display': _format_distance(distance),
        'duration_display': _format_duration(duration_sec),
        'duration_seconds': duration_sec,
        'activity_type': (
            {'slug': at.slug or '', 'name': at.name}
            if at is not None
            else None
        ),
    }


def _planned_brief(item) -> dict:
    duration_sec = int(item.duration_seconds or 0)
    return {
        'id': item.pk,
        'name': item.name or 'План',
        'duration_seconds': duration_sec,
        'duration_display': _format_duration(duration_sec),
    }


def build_calendar(
    qs: QuerySet,
    year: Optional[int] = None,
    today: Optional[Union[date_cls, datetime]] = None,
    planned_qs: Optional[QuerySet] = None,
) -> dict:
    """Build year calendar payload for an owner-scoped activity queryset."""
    today_date = _today(today)
    current_year = today_date.year
    years = available_years(qs, today=today_date)

    if year is not None:
        selected = int(year)
    else:
        selected = current_year

    if selected not in years:
        years = sorted(set(years) | {selected}, reverse=True)

    start, end = year_bounds(selected)
    year_qs = (
        qs.filter(started_at__gte=start, started_at__lt=end)
        .select_related('activity_type')
        .only(
            'id',
            'title',
            'started_at',
            'distance',
            'duration',
            'elevation_gain',
            'activity_type',
            'activity_type__slug',
            'activity_type__name',
        )
        .order_by('started_at', 'id')
    )

    tz = _tz()
    by_day: dict[str, list] = defaultdict(list)
    by_month_days: dict[int, dict[str, list]] = {m: {} for m in range(1, 13)}
    by_month_planned: dict[int, dict[str, list]] = {m: {} for m in range(1, 13)}
    month_distance = [Decimal('0')] * 13
    month_duration = [0] * 13
    week_duration: dict[date_cls, int] = defaultdict(int)

    total_distance = Decimal('0')
    total_duration = 0
    total_elevation = Decimal('0')
    count = 0

    for activity in year_qs.iterator(chunk_size=500):
        local_dt = timezone.localtime(activity.started_at, tz)
        day = local_dt.date()
        day_key = day.isoformat()
        month = day.month
        distance = activity.distance or Decimal('0')
        duration_sec = _duration_seconds(activity.duration)
        elevation = activity.elevation_gain or Decimal('0')

        brief = _activity_brief(activity)
        by_day[day_key].append(brief)
        by_month_days[month][day_key] = by_day[day_key]
        month_distance[month] += distance
        month_duration[month] += duration_sec
        week_start = _monday_on_or_before(day)
        week_duration[week_start] += duration_sec

        total_distance += distance
        total_duration += duration_sec
        total_elevation += elevation
        count += 1

    year_start = date_cls(selected, 1, 1)
    year_end = date_cls(selected, 12, 31)

    if planned_qs is not None:
        planned_by_day: dict[str, list] = defaultdict(list)
        planned_year_qs = (
            planned_qs.filter(
                scheduled_on__gte=year_start,
                scheduled_on__lte=year_end,
            )
            .only('id', 'name', 'duration_seconds', 'scheduled_on', 'sort_order')
            .order_by('scheduled_on', 'sort_order', 'id')
        )
        for item in planned_year_qs.iterator(chunk_size=500):
            day_key = item.scheduled_on.isoformat()
            planned_by_day[day_key].append(_planned_brief(item))
            by_month_planned[item.scheduled_on.month][day_key] = planned_by_day[day_key]

    first_monday = _monday_on_or_before(year_start)
    weeks = []
    cursor = first_monday
    while cursor <= year_end:
        sec = week_duration.get(cursor, 0)
        weeks.append({
            'week_start': cursor.isoformat(),
            'duration_seconds': sec,
            'duration_display': _format_duration(sec),
        })
        cursor += timedelta(days=7)

    months = [
        {
            'month': month,
            'distance_display': _format_distance(month_distance[month]),
            'duration_display': _format_duration(month_duration[month]),
            'days': by_month_days[month],
            'planned_days': by_month_planned[month],
        }
        for month in range(1, 13)
    ]

    return {
        'year': selected,
        'years': years,
        'totals': {
            'distance_display': _format_distance(total_distance),
            'duration_display': _format_duration(total_duration),
            'duration_seconds': total_duration,
            'elevation_display': _format_elevation(total_elevation),
            'count': count,
            'count_display': str(count),
        },
        'weeks': weeks,
        'months': months,
    }
