"""Celery tasks for workout plan / Intervals calendar sync."""

from __future__ import annotations

import logging
from datetime import date
from typing import Any, Optional

from celery import shared_task
from celery.exceptions import SoftTimeLimitExceeded
from django.contrib.auth import get_user_model

from integrations.intervals_client import IntervalsApiError
from workouts.intervals_plan_sync import sync_planned_with_intervals
from workouts.plan_sync_lock import release_plan_sync_lock

logger = logging.getLogger(__name__)
Profile = get_user_model()

_SYNC_SOFT_TIME_LIMIT = 10 * 60
_SYNC_TIME_LIMIT = 11 * 60


def _parse_iso_date(value: Optional[str]) -> Optional[date]:
    if not value:
        return None
    return date.fromisoformat(str(value)[:10])


@shared_task(
    bind=True,
    max_retries=0,
    soft_time_limit=_SYNC_SOFT_TIME_LIMIT,
    time_limit=_SYNC_TIME_LIMIT,
)
def sync_planned_workouts(
    self,
    profile_id: int,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    ftp: Optional[int] = None,
) -> dict[str, Any]:
    """Pull then push planned workouts for a profile (non-blocking for gunicorn)."""
    task_id = self.request.id or ''
    try:
        try:
            profile = Profile.objects.get(pk=profile_id)
        except Profile.DoesNotExist:
            return {'ok': False, 'error': 'profile_not_found'}

        try:
            result = sync_planned_with_intervals(
                profile,
                date_from=_parse_iso_date(date_from),
                date_to=_parse_iso_date(date_to),
                ftp=ftp,
            )
        except SoftTimeLimitExceeded as exc:
            logger.warning('Plan sync soft time limit profile_id=%s', profile_id)
            return {'ok': False, 'error': str(exc)}
        except IntervalsApiError as exc:
            logger.warning('Plan sync Intervals error profile_id=%s: %s', profile_id, exc)
            return {'ok': False, 'error': str(exc)}
        except Exception as exc:
            logger.exception('Plan sync failed profile_id=%s', profile_id)
            return {'ok': False, 'error': str(exc)}

        return {'ok': True, **result}
    finally:
        if task_id:
            release_plan_sync_lock(profile_id, task_id)
