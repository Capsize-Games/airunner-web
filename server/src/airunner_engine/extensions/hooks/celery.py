"""Celery hooks for :class:`ExtensionConfig`."""

from __future__ import annotations


class CeleryHooksMixin:
    """Celery config contributed by an extension.

    The engine owns no product task modules. An extension that has
    background work contributes it here instead of the engine naming
    the extension's modules (plan phase 1).
    """

    def celery_task_modules(self) -> list[str]:
        """Return dotted task modules every worker must import.

        Celery registers a task only when its module is imported, and a
        worker imports only the app module, so anything not listed here
        enqueues fine and then never runs.
        """
        return []

    def celery_task_routes(self) -> dict:
        """Return Celery ``task_routes`` entries for those modules.

        A task with no route falls through to Celery's built-in default
        queue name, which no worker in this stack listens on — so a task
        without an entry here is silently never executed.
        """
        return {}

    def celery_beat_schedule(self) -> dict:
        """Return Celery Beat schedule entries for periodic tasks."""
        return {}
