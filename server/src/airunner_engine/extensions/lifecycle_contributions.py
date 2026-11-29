"""Startup/shutdown tasks contributed by extensions.

The engine's ``lifespan()`` must not import a product's background
tasks (WS forwarders, gateway connections) by literal path. See
``plans/repo-separation.md`` phase 1 (issue #251).
"""

from __future__ import annotations

import logging

from airunner_engine.extensions.loader import get_loader

logger = logging.getLogger(__name__)


def start_background_tasks() -> dict[str, list]:
    """Start every loaded extension's background tasks.

    Returns a mapping of extension name to the tasks it started, so
    :func:`stop_background_tasks` can hand each extension back only
    its own tasks on shutdown.
    """
    started: dict[str, list] = {}
    for config in get_loader().load().values():
        try:
            tasks = config.start_background_tasks()
        except Exception:
            logger.error(
                "Extension %s failed to start its background tasks.",
                config.name,
                exc_info=True,
            )
            continue
        if tasks:
            started[config.name] = tasks
    return started


async def stop_background_tasks(started: dict[str, list]) -> None:
    """Stop every extension's background tasks from ``started``."""
    for config in get_loader().load().values():
        tasks = started.get(config.name)
        if not tasks:
            continue
        try:
            await config.stop_background_tasks(tasks)
        except Exception:
            logger.error(
                "Extension %s failed to stop its background tasks.",
                config.name,
                exc_info=True,
            )


__all__ = [
    "start_background_tasks",
    "stop_background_tasks",
]
