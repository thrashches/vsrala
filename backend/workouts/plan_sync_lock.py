"""Redis lock so one plan↔Intervals sync runs per profile at a time."""

from __future__ import annotations

import logging
from typing import Optional

import redis
from django.conf import settings

logger = logging.getLogger(__name__)

_LOCK_TTL_SECONDS = 15 * 60
_ACTIVE_STATES = frozenset({'PENDING', 'RECEIVED', 'STARTED', 'RETRY'})


def _client() -> redis.Redis:
    return redis.from_url(settings.CELERY_BROKER_URL, decode_responses=True)


def _lock_key(profile_id: int) -> str:
    return f'vsrala:plan-sync:lock:{profile_id}'


def _owner_key(task_id: str) -> str:
    return f'vsrala:plan-sync:owner:{task_id}'


def get_active_plan_sync_task_id(profile_id: int) -> Optional[str]:
    """Return task id if a sync for this profile is still running."""
    try:
        r = _client()
        task_id = r.get(_lock_key(profile_id))
    except redis.RedisError:
        logger.exception('Redis unavailable while reading plan sync lock')
        return None
    if not task_id:
        return None

    from celery.result import AsyncResult

    state = AsyncResult(task_id).state
    if state in _ACTIVE_STATES:
        return task_id
    # Stale lock from a finished/crashed worker
    try:
        release_plan_sync_lock(profile_id, task_id)
    except redis.RedisError:
        logger.exception('Failed to clear stale plan sync lock')
    return None


def acquire_plan_sync_lock(profile_id: int, task_id: str) -> bool:
    """Try to own the per-profile lock. Returns False if another sync holds it."""
    try:
        r = _client()
        ok = bool(r.set(_lock_key(profile_id), task_id, nx=True, ex=_LOCK_TTL_SECONDS))
        if ok:
            r.set(_owner_key(task_id), str(profile_id), ex=_LOCK_TTL_SECONDS)
        return ok
    except redis.RedisError:
        logger.exception('Redis unavailable while acquiring plan sync lock')
        # Fail open: still run sync so a Redis blip does not block the feature.
        # Best-effort owner mark for status polling if Redis recovers mid-flight.
        try:
            _client().set(_owner_key(task_id), str(profile_id), ex=_LOCK_TTL_SECONDS)
        except redis.RedisError:
            pass
        return True


def release_plan_sync_lock(profile_id: int, task_id: str) -> None:
    """Release lock only if this task still owns it.

    Keeps the owner→task mapping a bit longer so the client can poll the final
    status after the lock is freed.
    """
    try:
        r = _client()
        current = r.get(_lock_key(profile_id))
        if current == task_id:
            r.delete(_lock_key(profile_id))
        if r.exists(_owner_key(task_id)):
            r.expire(_owner_key(task_id), _LOCK_TTL_SECONDS)
    except redis.RedisError:
        logger.exception('Redis unavailable while releasing plan sync lock')


def plan_sync_task_owner(task_id: str) -> Optional[int]:
    """Profile id that started this task, if still known."""
    try:
        r = _client()
        raw = r.get(_owner_key(task_id))
    except redis.RedisError:
        logger.exception('Redis unavailable while reading plan sync owner')
        return None
    if not raw:
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None
