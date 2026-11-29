"""Result of one lean world-tick pass over a single chatbot."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class TickResult:
    """Immutable per-chatbot outcome of a tick pass."""

    chatbot_id: int
    ticked: bool
    tier: str
    handlers_run: int = 0
    handler_errors: int = 0
    skipped_reason: Optional[str] = None
