"""Keep transport logs behind the application's privacy filter."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from uvicorn.config import LOGGING_CONFIG


def private_log_config() -> dict[str, Any]:
    """Filter Uvicorn's own handlers, including WebSocket URL messages."""
    config = deepcopy(LOGGING_CONFIG)
    config["filters"] = {
        "privacy": {
            "()": (
                "airunner_engine.utils.application.log_hygiene."
                "LogHygieneFilter"
            )
        }
    }
    for handler in config["handlers"].values():
        handler.setdefault("filters", []).append("privacy")
    return config
