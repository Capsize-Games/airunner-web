"""WorldTickDriver — one cheap scheduled pass over due chatbots.

The driver owns gating (who is due) and bookkeeping (last_tick_at /
world_tier columns). Per-bot work arrives as injected handler
callables, so Phase 2 spikeforge SNN modules plug in through
register_handler without touching this file. No LLM calls here.
"""

from __future__ import annotations

import datetime
import logging
from typing import Any, Callable, Optional

from airunner_engine.llm.world_tick import (
    TIER_FROZEN,
    absence_seconds,
    default_last_user_message_at,
    default_load_chatbots,
    default_save_tick,
    resolve_tier,
    should_tick,
)
from airunner_engine.llm.world_tick_result import TickResult

logger = logging.getLogger(__name__)

Handler = Callable[[Any], None]


class WorldTickDriver:
    """Ticks due chatbots through registered handlers, then saves."""

    def __init__(
        self,
        handlers: Optional[list[Handler]] = None,
        load_chatbots: Callable[[], list] | None = None,
        save_tick: Callable[..., None] | None = None,
        last_message_at: Callable[[int], Any] | None = None,
        clock: Callable[[], datetime.datetime] | None = None,
    ) -> None:
        self._handlers: list[Handler] = list(handlers or [])
        self._load = load_chatbots or default_load_chatbots
        self._save = save_tick or default_save_tick
        self._last_msg = last_message_at or (
            default_last_user_message_at
        )
        self._clock = clock or datetime.datetime.utcnow

    def register_handler(self, handler: Handler) -> None:
        """Add a per-bot tick handler (Phase 2 seam)."""
        self._handlers.append(handler)

    def tick_once(self) -> list[TickResult]:
        """Tick every due chatbot once; return per-bot results."""
        results = [self.tick_chatbot(bot) for bot in self._load()]
        ticked = sum(1 for r in results if r.ticked)
        logger.info(
            "World tick pass: bots=%d ticked=%d",
            len(results),
            ticked,
        )
        return results

    def tick_chatbot(self, chatbot: Any) -> TickResult:
        """Tick one chatbot if its tier interval has elapsed."""
        now = self._clock()
        last_msg = self._last_msg(chatbot.id)
        tier = resolve_tier(absence_seconds(last_msg, now))
        last_tick = getattr(chatbot, "last_tick_at", None)
        if tier == TIER_FROZEN:
            return TickResult(
                chatbot_id=chatbot.id,
                ticked=False,
                tier=tier,
                skipped_reason="frozen",
            )
        if not should_tick(last_tick, tier, now):
            return TickResult(
                chatbot_id=chatbot.id,
                ticked=False,
                tier=tier,
                skipped_reason="interval_not_elapsed",
            )
        return self._run_handlers(chatbot, tier, now)

    def _run_handlers(
        self,
        chatbot: Any,
        tier: str,
        now: datetime.datetime,
    ) -> TickResult:
        """Run handlers, save tick columns, return the outcome."""
        errors = 0
        for handler in self._handlers:
            try:
                handler(chatbot)
            except Exception:
                errors += 1
                logger.exception(
                    "World tick handler failed for chatbot %s",
                    chatbot.id,
                )
        self._save(chatbot.id, tier, now)
        return TickResult(
            chatbot_id=chatbot.id,
            ticked=True,
            tier=tier,
            handlers_run=len(self._handlers),
            handler_errors=errors,
        )
