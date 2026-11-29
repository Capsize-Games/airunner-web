"""Lifecycle hooks for :class:`ExtensionConfig`."""

from __future__ import annotations


class LifecycleHooksMixin:
    """Startup/shutdown hooks contributed by an extension.

    ``ready()`` runs synchronously during ``create_app()``, before
    there is necessarily a running event loop, so it cannot safely
    ``asyncio.create_task(...)`` itself. The background-task pair
    below runs from inside ``lifespan()`` instead, where a loop is
    running. A one-shot registration with nothing to cancel on
    shutdown (e.g. a signal handler) belongs in ``ready()``, not here
    (plan phase 1, issue #251).
    """

    def start_background_tasks(self) -> list:
        """Start this extension's background asyncio tasks.

        Called from inside ``lifespan()``, where a loop is running.
        Return the created ``asyncio.Task`` objects so they can be
        cancelled on shutdown; an empty list if this extension starts
        nothing.
        """
        return []

    async def stop_background_tasks(self, tasks: list) -> None:
        """Cancel this extension's background tasks from
        :meth:`start_background_tasks`.

        Only called with the tasks this same extension returned.
        """

    def ready(self) -> None:
        """Called once after the extension and its hooks are loaded.

        Override for one-time initialisation (e.g. registering signals).
        """
