"""Bidirectional sync of planned workouts with Intervals.icu calendar events."""

from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Any, Optional

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from integrations.intervals_client import IntervalsApiError, IntervalsClient
from integrations.models import IntervalsConnection
from workouts.intervals_syntax import parse_and_estimate
from workouts.models import PlannedWorkout

logger = logging.getLogger(__name__)

EXTERNAL_ID_PREFIX = 'vsrala-planned-'


def _external_id(planned_id: int) -> str:
    return f'{EXTERNAL_ID_PREFIX}{planned_id}'


def _is_foreign_external_id(external: str) -> bool:
    """True when another app owns the Intervals event (e.g. TriCoo)."""
    ext = str(external or '').strip()
    if not ext:
        return False
    return not ext.startswith(EXTERNAL_ID_PREFIX)


def _parse_local_date(value: Any) -> Optional[date]:
    if not value:
        return None
    text = str(value)
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _normalize_name(value: str) -> str:
    return ' '.join(str(value or '').lower().split())


def _event_description(event: dict[str, Any]) -> str:
    desc = (event.get('description') or '').strip()
    if desc:
        return desc
    name = (event.get('name') or '').strip()
    return f'- 1h 70%\n' if not name else f'# {name}\n- 1h 70%\n'


def _event_payload(item: PlannedWorkout, *, include_external_id: bool = True) -> dict[str, Any]:
    payload: dict[str, Any] = {
        'category': 'WORKOUT',
        'start_date_local': f'{item.scheduled_on.isoformat()}T00:00:00',
        'name': item.name or 'Workout',
        'description': item.description or '',
        'type': 'Ride',
    }
    if include_external_id:
        payload['external_id'] = _external_id(item.pk)
    return payload


def _client_for_profile(profile) -> tuple[IntervalsConnection, IntervalsClient]:
    try:
        connection = profile.intervals_connection
    except IntervalsConnection.DoesNotExist as exc:
        raise IntervalsApiError('Intervals.icu не подключён') from exc
    if not connection.is_active or not connection.api_key:
        raise IntervalsApiError('Intervals.icu не подключён')
    client = IntervalsClient(
        api_key=connection.api_key,
        athlete_id=connection.athlete_id or '0',
    )
    return connection, client


def _find_local_for_event(
    profile,
    *,
    event_id: int,
    external: str,
    scheduled: date,
    name: str,
) -> Optional[PlannedWorkout]:
    planned = (
        PlannedWorkout.objects.select_for_update()
        .filter(profile=profile, intervals_event_id=event_id)
        .first()
    )
    if planned is not None:
        return planned

    if external.startswith(EXTERNAL_ID_PREFIX):
        try:
            local_id = int(external[len(EXTERNAL_ID_PREFIX) :])
        except ValueError:
            local_id = None
        if local_id:
            planned = (
                PlannedWorkout.objects.select_for_update()
                .filter(profile=profile, pk=local_id)
                .first()
            )
            if planned is not None:
                return planned

    # Link an unlinked local row on the same day with the same name
    # (avoids a second copy after a previous broken sync).
    name_norm = _normalize_name(name)
    candidates = (
        PlannedWorkout.objects.select_for_update()
        .filter(profile=profile, scheduled_on=scheduled)
        .filter(Q(intervals_event_id__isnull=True) | Q(intervals_event_id=event_id))
        .order_by('pk')
    )
    for candidate in candidates:
        if _normalize_name(candidate.name) == name_norm:
            return candidate
    return None


def _apply_event_to_planned(
    planned: PlannedWorkout,
    *,
    scheduled: date,
    name: str,
    description: str,
    metrics: dict[str, Any],
    event_id: int,
) -> None:
    planned.scheduled_on = scheduled
    planned.name = name[:200]
    planned.description = description
    planned.workout_doc = metrics['workout_doc']
    planned.duration_seconds = metrics['duration_seconds']
    planned.planned_load = metrics['planned_load']
    planned.intervals_event_id = int(event_id)
    planned.save(
        update_fields=[
            'scheduled_on',
            'name',
            'description',
            'workout_doc',
            'duration_seconds',
            'planned_load',
            'intervals_event_id',
            'updated_at',
        ]
    )


def _dedupe_local_after_pull(profile, date_from: date, date_to: date) -> int:
    """Remove local duplicates left from earlier sync bugs.

    Keeps the row linked to Intervals (or the oldest) for each (date, name).
    """
    removed = 0
    qs = PlannedWorkout.objects.filter(
        profile=profile,
        scheduled_on__gte=date_from,
        scheduled_on__lte=date_to,
    ).order_by('scheduled_on', 'name', 'pk')

    groups: dict[tuple[str, str], list[PlannedWorkout]] = {}
    for item in qs:
        key = (item.scheduled_on.isoformat(), _normalize_name(item.name))
        groups.setdefault(key, []).append(item)

    for items in groups.values():
        if len(items) < 2:
            continue
        linked = [i for i in items if i.intervals_event_id]
        keep = linked[0] if linked else items[0]
        for item in items:
            if item.pk == keep.pk:
                continue
            # Only drop clear copies: unlinked, or same Intervals id (shouldn't happen)
            if item.intervals_event_id and item.intervals_event_id != keep.intervals_event_id:
                continue
            item.delete()
            removed += 1
    return removed


def pull_planned_from_intervals(
    profile,
    *,
    date_from: date,
    date_to: date,
    ftp: Optional[int] = None,
) -> dict[str, int]:
    """Import WORKOUT events from Intervals into PlannedWorkout."""
    connection, client = _client_for_profile(profile)
    events = client.list_events(
        date_from.isoformat(),
        date_to.isoformat(),
        category='WORKOUT',
    )

    created = 0
    updated = 0
    skipped = 0
    seen_event_ids: set[int] = set()

    for event in events:
        if (event.get('category') or '').upper() != 'WORKOUT':
            skipped += 1
            continue
        event_id = event.get('id')
        scheduled = _parse_local_date(event.get('start_date_local'))
        if event_id is None or scheduled is None:
            skipped += 1
            continue
        event_id = int(event_id)
        if event_id in seen_event_ids:
            skipped += 1
            continue
        seen_event_ids.add(event_id)

        name = (event.get('name') or '').strip() or 'Тренировка'
        description = _event_description(event)
        try:
            metrics = parse_and_estimate(description, ftp=ftp)
        except Exception:
            logger.exception('Failed to parse Intervals event %s', event_id)
            skipped += 1
            continue

        external = str(event.get('external_id') or '')
        with transaction.atomic():
            planned = _find_local_for_event(
                profile,
                event_id=event_id,
                external=external,
                scheduled=scheduled,
                name=name,
            )
            if planned is None:
                PlannedWorkout.objects.create(
                    profile=profile,
                    scheduled_on=scheduled,
                    name=name[:200],
                    description=description,
                    workout_doc=metrics['workout_doc'],
                    duration_seconds=metrics['duration_seconds'],
                    planned_load=metrics['planned_load'],
                    intervals_event_id=event_id,
                )
                created += 1
            else:
                _apply_event_to_planned(
                    planned,
                    scheduled=scheduled,
                    name=name,
                    description=description,
                    metrics=metrics,
                    event_id=event_id,
                )
                updated += 1

    removed = _dedupe_local_after_pull(profile, date_from, date_to)

    connection.last_synced_at = timezone.now()
    connection.last_error = ''
    connection.save(update_fields=['last_synced_at', 'last_error', 'updated_at'])

    return {
        'created': created,
        'updated': updated,
        'skipped': skipped,
        'deduped': removed,
    }


def push_planned_to_intervals(
    profile,
    *,
    date_from: date,
    date_to: date,
) -> dict[str, int]:
    """Export local PlannedWorkout rows to Intervals calendar without duplicating.

    - Already linked rows are updated by Intervals event id (without rewriting
      foreign external_id values — Intervals rejects that with HTTP 422).
    - Events owned by another app (e.g. TriCoo) are left alone on push.
    - New local-only rows are created once with a stable external_id.
    """
    connection, client = _client_for_profile(profile)
    planned_qs = PlannedWorkout.objects.filter(
        profile=profile,
        scheduled_on__gte=date_from,
        scheduled_on__lte=date_to,
    ).order_by('scheduled_on', 'sort_order', 'pk')

    remote_events = client.list_events(
        date_from.isoformat(),
        date_to.isoformat(),
        category='WORKOUT',
    )
    remote_ext_by_id: dict[int, str] = {}
    for event in remote_events:
        if (event.get('category') or '').upper() not in ('', 'WORKOUT'):
            continue
        event_id = event.get('id')
        if event_id is None:
            continue
        remote_ext_by_id[int(event_id)] = str(event.get('external_id') or '')

    updated = 0
    created = 0
    linked = 0
    skipped_foreign = 0
    to_create: list[PlannedWorkout] = []

    for item in planned_qs:
        if item.intervals_event_id:
            remote_ext = remote_ext_by_id.get(int(item.intervals_event_id))
            if remote_ext is not None and _is_foreign_external_id(remote_ext):
                skipped_foreign += 1
                continue
            try:
                # Never send external_id on update: Intervals only allows the
                # creating app to change it (422 otherwise).
                client.update_event(
                    item.intervals_event_id,
                    _event_payload(item, include_external_id=False),
                )
                updated += 1
            except IntervalsApiError as exc:
                # Event was deleted on Intervals — recreate on next pass
                if exc.status_code == 404:
                    item.intervals_event_id = None
                    item.save(update_fields=['intervals_event_id', 'updated_at'])
                    to_create.append(item)
                else:
                    raise
        else:
            to_create.append(item)

    if to_create:
        payload = [_event_payload(item, include_external_id=True) for item in to_create]
        id_by_external = {_external_id(item.pk): item.pk for item in to_create}
        results = client.upsert_events(payload)
        for event in results:
            ext = str(event.get('external_id') or '')
            event_id = event.get('id')
            local_id = id_by_external.get(ext)
            if local_id is None or event_id is None:
                continue
            PlannedWorkout.objects.filter(profile=profile, pk=local_id).update(
                intervals_event_id=int(event_id),
            )
            created += 1
            linked += 1

    connection.last_synced_at = timezone.now()
    connection.last_error = ''
    connection.save(update_fields=['last_synced_at', 'last_error', 'updated_at'])

    return {
        'pushed': updated + created,
        'updated': updated,
        'created': created,
        'linked': linked,
        'skipped_foreign': skipped_foreign,
    }


def sync_planned_with_intervals(
    profile,
    *,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    ftp: Optional[int] = None,
) -> dict[str, Any]:
    """Pull then push planned workouts for a window around today."""
    today = timezone.localdate()
    if date_from is None:
        date_from = today - timedelta(days=14)
    if date_to is None:
        date_to = today + timedelta(days=60)

    pulled = pull_planned_from_intervals(
        profile,
        date_from=date_from,
        date_to=date_to,
        ftp=ftp,
    )
    pushed = push_planned_to_intervals(
        profile,
        date_from=date_from,
        date_to=date_to,
    )
    return {
        'from': date_from.isoformat(),
        'to': date_to.isoformat(),
        'pull': pulled,
        'push': pushed,
    }
