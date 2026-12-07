"""Atomic single-use JTI tracking for refresh and OAuth handoff tokens.

Uses Redis DB 3 (``SET key 1 EX ttl NX``) when ``AIRUNNER_REDIS_URL``
is configured and the process is not in offline/Local Node mode.
Falls back to a bounded thread-safe in-memory TTL store for Local Node
and isolated unit tests.
"""

from __future__ import annotations

import logging
import os
import threading
import time

from airunner_engine.conf.env_flags import is_offline_mode

logger = logging.getLogger(__name__)

_KEY_PREFIX = "auth_jti:"
_MAX_LOCAL_ENTRIES = 8192
_lock = threading.Lock()
_local_consumed: dict[tuple[str, str], float] = {}


def _redis_configured() -> bool:
    """Return True when Redis should be used for cross-worker JTI state."""
    if is_offline_mode():
        return False
    return bool(os.environ.get("AIRUNNER_REDIS_URL", "").strip())


def _consume_redis(key: str, ttl_seconds: int) -> bool | None:
    """Try atomic SET NX in Redis; return None if Redis is unreachable."""
    try:
        from airunner_engine.tasks.redis_client import cache_redis

        client = cache_redis()
        return bool(client.set(key, "1", ex=max(ttl_seconds, 1), nx=True))
    except Exception:
        logger.warning(
            "Redis unavailable for JTI tracking; falling back to local store",
            exc_info=True,
        )
        return None


def _sweep_expired(now: float) -> None:
    """Evict expired entries from the in-memory JTI map (caller holds lock)."""
    expired = [k for k, exp in _local_consumed.items() if exp <= now]
    for key in expired:
        _local_consumed.pop(key, None)


def _consume_local(namespace: str, jti: str, ttl_seconds: int) -> bool:
    """Atomically record *(namespace, jti)* in process memory."""
    now = time.monotonic()
    composite = (namespace, jti)
    with _lock:
        if len(_local_consumed) >= _MAX_LOCAL_ENTRIES:
            _sweep_expired(now)
            if len(_local_consumed) >= _MAX_LOCAL_ENTRIES:
                _local_consumed.clear()
        existing = _local_consumed.get(composite)
        if existing is not None and existing > now:
            return False
        _local_consumed[composite] = now + max(ttl_seconds, 1)
        return True


def consume_jti(namespace: str, jti: str, ttl_seconds: int) -> bool:
    """Mark *jti* consumed under *namespace*.

    Returns ``True`` on first use, ``False`` if *jti* is empty or was
    already consumed (replay detected).
    """
    if not jti or not isinstance(jti, str):
        return False
    if _redis_configured():
        redis_result = _consume_redis(
            f"{_KEY_PREFIX}{namespace}:{jti}", ttl_seconds
        )
        if redis_result is not None:
            return redis_result
    return _consume_local(namespace, jti, ttl_seconds)


def clear_local_jtis() -> None:
    """Clear the in-process JTI table (test helper)."""
    with _lock:
        _local_consumed.clear()


__all__ = ["clear_local_jtis", "consume_jti"]
