"""Celery configuration contributed by extensions.

The engine owns no product task modules. Anything with background work
declares it on its :class:`ExtensionConfig` and the Celery app asks for
the aggregate here, so ``tasks/celery_app.py`` never names a product.

See ``plans/repo-separation.md`` phase 1.
"""

from __future__ import annotations

import importlib.util
import logging

from airunner_engine.extensions.loader import get_loader

logger = logging.getLogger(__name__)


def _importable(module_path: str) -> bool:
    """Return True when ``module_path`` can actually be imported."""
    try:
        return importlib.util.find_spec(module_path) is not None
    except (ImportError, ValueError):
        return False


def task_modules() -> list[str]:
    """Return every importable task module contributed by extensions.

    A module that cannot be imported is dropped with a warning rather
    than raising: a stale entry must not stop the whole worker from
    starting, but it must not pass unnoticed either, because the tasks
    it would have registered will silently never run.
    """
    modules: list[str] = []
    for config in get_loader().load().values():
        for path in config.celery_task_modules():
            if path in modules:
                continue
            if _importable(path):
                modules.append(path)
            else:
                logger.warning(
                    "Extension %s lists Celery task module %s, which "
                    "cannot be imported; its tasks will not run.",
                    config.name,
                    path,
                )
    return modules


def task_routes() -> dict:
    """Return the merged ``task_routes`` contributed by extensions."""
    routes: dict = {}
    for config in get_loader().load().values():
        routes.update(config.celery_task_routes())
    return routes


def beat_schedule() -> dict:
    """Return the merged Beat schedule contributed by extensions."""
    schedule: dict = {}
    for config in get_loader().load().values():
        try:
            schedule.update(config.celery_beat_schedule())
        except Exception:
            # An extension that cannot build its schedule must not take
            # the Beat process down with it — but an empty schedule
            # means its periodic tasks never run, so say so loudly.
            logger.error(
                "Extension %s failed to build its Beat schedule; its "
                "periodic tasks will not run.",
                config.name,
                exc_info=True,
            )
    return schedule


__all__ = ["task_modules", "task_routes", "beat_schedule"]
