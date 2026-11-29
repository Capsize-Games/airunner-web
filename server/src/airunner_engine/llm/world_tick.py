"""Lean world-tick gating: dormancy tiers and chatbot tick columns.

Replaces the orchestration removed in bbd8bb204 (three asyncio loops
plus LLM-heavy per-bot engines) with cheap, scheduled, observable
bookkeeping. This module holds the pure gating logic plus the default
database adapters; see world_tick_driver.py and world_tick_loop.py.

Tier intervals follow the Living World architecture wiki doc:
active < 1 week absent (5 min), quiet < 3 months (6 hr), dormant
< 6 months (24 hr), frozen beyond that (never ticks).
"""

from __future__ import annotations

import datetime
import logging
from typing import Any, Callable, Optional

logger = logging.getLogger(__name__)

TIER_ACTIVE = "active"
TIER_QUIET = "quiet"
TIER_DORMANT = "dormant"
TIER_FROZEN = "frozen"

_INTERVALS: dict[str, Optional[float]] = {
    TIER_ACTIVE: 300.0,
    TIER_QUIET: 21600.0,
    TIER_DORMANT: 86400.0,
    TIER_FROZEN: None,
}

_WEEK_SECONDS = 7 * 86400.0
_THREE_MONTH_SECONDS = 90 * 86400.0
_SIX_MONTH_SECONDS = 180 * 86400.0


def absence_seconds(
    last_user_message_at: Optional[datetime.datetime],
    now: datetime.datetime,
) -> float:
    """Return seconds since the last user message (inf if never)."""
    if last_user_message_at is None:
        return float("inf")
    return max(0.0, (now - last_user_message_at).total_seconds())


def resolve_tier(absence: float) -> str:
    """Return the dormancy tier for an absence duration in seconds."""
    if absence < _WEEK_SECONDS:
        return TIER_ACTIVE
    if absence < _THREE_MONTH_SECONDS:
        return TIER_QUIET
    if absence < _SIX_MONTH_SECONDS:
        return TIER_DORMANT
    return TIER_FROZEN


def tier_interval_seconds(tier: str) -> Optional[float]:
    """Return the tick interval for a tier (None means never)."""
    return _INTERVALS.get(tier)


def should_tick(
    last_tick_at: Optional[datetime.datetime],
    tier: str,
    now: datetime.datetime,
) -> bool:
    """Return True when the tier interval has elapsed since last tick."""
    interval = _INTERVALS.get(tier)
    if interval is None:
        return False
    if last_tick_at is None:
        return True
    elapsed = (now - last_tick_at).total_seconds()
    return elapsed >= interval


def default_last_user_message_at(chatbot_id: int) -> Any:
    """Return the newest session message time for a chatbot."""
    from airunner_engine.database.models.chat_session import (
        ChatSession,
    )

    session = (
        ChatSession.objects.query()
        .filter(ChatSession.chatbot_id == chatbot_id)
        .order_by(ChatSession.last_message_at.desc())
        .first()
    )
    return getattr(session, "last_message_at", None)


def default_load_chatbots() -> list:
    """Return all chatbots for the current tenant (empty on failure)."""
    try:
        from airunner_engine.database.models.chatbot import Chatbot

        return list(Chatbot.objects.all() or [])
    except Exception:
        logger.exception("World tick failed to load chatbots")
        return []


def default_save_tick(
    chatbot_id: int,
    tier: str,
    now: datetime.datetime,
    save: Optional[Callable[..., None]] = None,
) -> None:
    """Persist last_tick_at and world_tier for one chatbot."""
    try:
        if save is None:
            from airunner_engine.database.models.chatbot import (
                Chatbot,
            )

            save = Chatbot.objects.update
        save(chatbot_id, last_tick_at=now, world_tier=tier)
    except Exception:
        logger.exception(
            "World tick failed to save tick for chatbot %s",
            chatbot_id,
        )
