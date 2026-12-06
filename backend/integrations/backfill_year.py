"""Gentle year-to-date activity backfill that does not touch regular sync cursors."""

from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Any, Optional

from django.utils import timezone as dj_timezone

from .dedup import known_external_ids
from .intervals_client import IntervalsClient
from .models import GarminConnection, IntervalsConnection
from . import garmin_sync as garmin_sync_service
from . import sync as intervals_sync_service

logger = logging.getLogger(__name__)

DEFAULT_IMPORT_LIMIT = 3
DEFAULT_CHUNK_DAYS = 14
DEFAULT_STEP_DELAY = 60
SOURCE_INTERVALS = 'intervals'
SOURCE_GARMIN = 'garmin'


def year_window(year: Optional[int] = None) -> tuple[date, date]:
    today = dj_timezone.localdate()
    selected = int(year) if year else today.year
    return date(selected, 1, 1), today + timedelta(days=1)


def jobs_for_profile(profile_id: int, *, year: Optional[int] = None) -> list[dict[str, Any]]:
    """Build sequential backfill jobs for active connections of one profile."""
    oldest, _newest = year_window(year)
    jobs: list[dict[str, Any]] = []

    intervals = (
        IntervalsConnection.objects
        .filter(profile_id=profile_id, is_active=True)
        .exclude(api_key='')
        .only('pk', 'profile_id')
        .first()
    )
    if intervals is not None:
        jobs.append({
            'source': SOURCE_INTERVALS,
            'connection_id': intervals.pk,
            'profile_id': profile_id,
            'cursor': oldest.isoformat(),
        })

    garmin = (
        GarminConnection.objects
        .filter(profile_id=profile_id, is_active=True)
        .exclude(api_key='')
        .only('pk', 'profile_id')
        .first()
    )
    if garmin is not None:
        jobs.append({
            'source': SOURCE_GARMIN,
            'connection_id': garmin.pk,
            'profile_id': profile_id,
            'cursor': oldest.isoformat(),
        })

    return jobs


def jobs_for_profiles(profile_ids: list[int], *, year: Optional[int] = None) -> list[dict[str, Any]]:
    jobs: list[dict[str, Any]] = []
    for profile_id in profile_ids:
        jobs.extend(jobs_for_profile(profile_id, year=year))
    return jobs


def run_job_step(
    job: dict[str, Any],
    *,
    year: Optional[int] = None,
    import_limit: int = DEFAULT_IMPORT_LIMIT,
    chunk_days: int = DEFAULT_CHUNK_DAYS,
    skip_enrichment: bool = True,
) -> dict[str, Any]:
    """
    Run one gentle step for a job.

    Returns:
      created, imported, done (bool), next_job (updated job or None if finished)
    Does not modify last_synced_at / initial_sync_done.
    """
    source = job.get('source')
    if source == SOURCE_INTERVALS:
        return _run_intervals_step(
            job,
            year=year,
            import_limit=import_limit,
            skip_enrichment=skip_enrichment,
        )
    if source == SOURCE_GARMIN:
        return _run_garmin_step(
            job,
            year=year,
            import_limit=import_limit,
            chunk_days=chunk_days,
            skip_enrichment=skip_enrichment,
        )
    return {
        'ok': False,
        'error': f'unknown_source:{source}',
        'created': 0,
        'imported': 0,
        'done': True,
        'next_job': None,
    }


def _run_intervals_step(
    job: dict[str, Any],
    *,
    year: Optional[int],
    import_limit: int,
    skip_enrichment: bool,
) -> dict[str, Any]:
    try:
        connection = IntervalsConnection.objects.select_related('profile').get(
            pk=job['connection_id'],
        )
    except IntervalsConnection.DoesNotExist:
        return {
            'ok': False,
            'error': 'not_found',
            'created': 0,
            'imported': 0,
            'done': True,
            'next_job': None,
        }

    if not connection.is_active or not connection.api_key:
        return {
            'ok': False,
            'error': 'inactive',
            'created': 0,
            'imported': 0,
            'done': True,
            'next_job': None,
        }

    oldest, newest = year_window(year)
    client = IntervalsClient(
        connection.api_key,
        athlete_id=connection.athlete_id or '0',
    )
    remote_activities = client.list_activities(
        oldest=oldest.isoformat(),
        newest=newest.isoformat(),
    )
    known_ids = known_external_ids(connection.profile, intervals_sync_service.EXTERNAL_SOURCE)

    created = 0
    imported_or_linked = 0
    has_more = False

    for remote in remote_activities:
        activity_id = str(remote.get('id') or '')
        if not activity_id or activity_id in known_ids:
            continue

        linked = intervals_sync_service.try_link_without_download(connection, remote)
        if linked is not None:
            known_ids.add(activity_id)
            imported_or_linked += 1
            continue

        if imported_or_linked >= import_limit:
            has_more = True
            break

        try:
            activity = intervals_sync_service.import_remote_activity(
                connection,
                client,
                remote,
                skip_enrichment=skip_enrichment,
            )
        except Exception:
            logger.exception(
                'Gentle Intervals backfill failed for %s / profile %s',
                activity_id,
                connection.profile_id,
            )
            continue
        if activity is None:
            continue

        known_ids.add(activity_id)
        imported_or_linked += 1
        if getattr(activity, '_was_created', False):
            created += 1

    connection.last_error = ''
    connection.save(update_fields=['last_error', 'updated_at'])

    return {
        'ok': True,
        'created': created,
        'imported': imported_or_linked,
        'done': not has_more,
        'next_job': dict(job) if has_more else None,
    }


def _run_garmin_step(
    job: dict[str, Any],
    *,
    year: Optional[int],
    import_limit: int,
    chunk_days: int,
    skip_enrichment: bool,
) -> dict[str, Any]:
    try:
        connection = GarminConnection.objects.select_related('profile').get(
            pk=job['connection_id'],
        )
    except GarminConnection.DoesNotExist:
        return {
            'ok': False,
            'error': 'not_found',
            'created': 0,
            'imported': 0,
            'done': True,
            'next_job': None,
        }

    if not connection.is_active or not connection.api_key:
        return {
            'ok': False,
            'error': 'inactive',
            'created': 0,
            'imported': 0,
            'done': True,
            'next_job': None,
        }

    _year_start, year_end = year_window(year)
    cursor_raw = job.get('cursor') or _year_start.isoformat()
    oldest = date.fromisoformat(str(cursor_raw))
    if oldest >= year_end:
        return {
            'ok': True,
            'created': 0,
            'imported': 0,
            'done': True,
            'next_job': None,
        }

    newest = min(oldest + timedelta(days=chunk_days), year_end)
    client = garmin_sync_service._client_for_connection(connection)
    remote_activities = garmin_sync_service._list_all_activities(
        client,
        start_date=oldest.isoformat(),
        end_date=newest.isoformat(),
    )
    known_ids = known_external_ids(connection.profile, garmin_sync_service.EXTERNAL_SOURCE)

    created = 0
    imported = 0
    has_more = False

    for remote in remote_activities:
        activity_id = str(remote.get('activityId') or remote.get('activityIdStr') or '')
        if not activity_id or activity_id in known_ids:
            continue
        if imported >= import_limit:
            has_more = True
            break
        try:
            activity = garmin_sync_service.import_remote_activity(
                connection,
                client,
                remote,
                skip_enrichment=skip_enrichment,
            )
        except Exception:
            logger.exception(
                'Gentle Garmin backfill failed for %s / profile %s',
                activity_id,
                connection.profile_id,
            )
            continue
        if activity is None:
            continue
        known_ids.add(activity_id)
        imported += 1
        if getattr(activity, '_was_created', False):
            created += 1

    connection.last_error = ''
    connection.save(update_fields=['last_error', 'updated_at'])

    if has_more:
        next_job = dict(job)
        next_job['cursor'] = oldest.isoformat()
        done = False
    elif newest < year_end:
        next_job = dict(job)
        next_job['cursor'] = newest.isoformat()
        done = False
    else:
        next_job = None
        done = True

    return {
        'ok': True,
        'created': created,
        'imported': imported,
        'done': done,
        'next_job': next_job,
        'window': {'oldest': oldest.isoformat(), 'newest': newest.isoformat()},
    }
