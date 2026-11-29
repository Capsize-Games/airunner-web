"""WorldTickLoop — single asyncio scheduler around WorldTickDriver.

One loop at one interval (default 5 minutes, the active-tier cadence);
quieter tiers self-skip via gating inside the driver. This replaces
the original three-loop design (full + observer + room ticks) that
bbd8bb204 removed for cost/complexity reasons.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Optional

from airunner_engine.llm.world_tick_driver import WorldTickDriver
from airunner_engine.llm.world_tick_result import TickResult

logger = logging.getLogger(__name__)

DEFAULT_TICK_INTERVAL_SECONDS = 300.0


class WorldTickLoop:
    """Schedules driver.tick_once on a fixed asyncio interval."""

    def __init__(
        self,
        driver: Optional[WorldTickDriver] = None,
        interval_seconds: float = DEFAULT_TICK_INTERVAL_SECONDS,
    ) -> None:
        self._driver = driver or WorldTickDriver()
        self._interval = interval_seconds
        self._running = False
        self._task: Optional[asyncio.Task] = None

    @property
    def running(self) -> bool:
        """Return True while the background task is scheduled."""
        return self._running

    def tick_once(self) -> list[TickResult]:
        """Run one synchronous pass; used by the loop and callers."""
        return self._driver.tick_once()

    def start(self) -> None:
        """Schedule the tick loop as an asyncio background task."""
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._run())
        logger.info(
            "WorldTickLoop started (interval=%ss)", self._interval
        )

    def stop(self) -> None:
        """Cancel the background task; safe to call when stopped."""
        self._running = False
        if self._task is not None:
            self._task.cancel()
        self._task = None
        logger.info("WorldTickLoop stopped")

    async def _run(self) -> None:
        """Sleep, then tick in a thread, until stopped."""
        while self._running:
            await asyncio.sleep(self._interval)
            try:
                await asyncio.to_thread(self._driver.tick_once)
            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("WorldTickLoop tick raised")
