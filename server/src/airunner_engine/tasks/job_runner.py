"""In-process job runner: handler registry + worker thread.

The execution half of the Local Node's Celery replacement.
Handlers are plain callables keyed by their Celery task name
(``register_handler``); ``resolve_handler`` falls back to
importing the dotted name, so a task body extracted to a plain
function is reachable by the same name ``send_task`` used.
``run_once`` claims one due job from ``job_queue``, executes
it off the event loop (worker thread) while a heartbeat
renews the lease (a long handler is never reclaimed under
itself; a dead worker's job still expires), and persists the
outcome — success, retryable failure, terminal error, or
``revoked`` when cancellation landed mid-run.

The queue API is re-exported here so call sites have one
import surface for the in-process backend.
"""

from __future__ import annotations

import contextvars
import importlib
import logging
import threading
from collections.abc import Callable, Iterator
from contextvars import ContextVar
from typing import Any

from airunner_engine.tasks.job_claim import claim_next, renew_lease
from airunner_engine.tasks.job_progress import (
    list_jobs,
    read_job,
    write_progress,
)
from airunner_engine.tasks.job_queue import (
    LEASE_SECONDS,
    Scope,
    default_scope,
    enqueue,
    finish,
    revoke,
)

logger = logging.getLogger(__name__)

Handler = Callable[..., Any]

HANDLERS: dict[str, Handler] = {}

_current_job: ContextVar[dict[str, Any] | None] = ContextVar(
    "airunner_current_job", default=None,
)


def current_job() -> dict[str, Any] | None:
    """Return the job payload executing on this thread, if any.

    Handlers use it for broker-free equivalents of Celery's
    ``self.request`` state (job id for progress writes,
    attempt counts for terminal-cleanup decisions).
    """
    job = _current_job.get()
    return dict(job) if job is not None else None


def register_handler(name: str, handler: Handler) -> None:
    """Register *handler* as the callable for job name *name*."""
    HANDLERS[name] = handler


def _import_dotted(name: str) -> Handler | None:
    """Import the callable at dotted *name*, longest module first."""
    parts = name.split(".")
    for split in range(len(parts) - 1, 0, -1):
        try:
            module = importlib.import_module(".".join(parts[:split]))
        except ImportError:
            continue
        target: Any = module
        for attr in parts[split:]:
            target = getattr(target, attr, None)
            if target is None:
                break
        if callable(target):
            return target
    return None


def resolve_handler(name: str) -> Handler | None:
    """Return the handler for *name*: registry, else dotted import.

    Importing may register a plain callable for *name* (task
    modules register on import); that registration wins over
    the dotted object itself (e.g. the Celery task wrapper).
    """
    if name in HANDLERS:
        return HANDLERS[name]
    imported = _import_dotted(name)
    return HANDLERS.get(name, imported)


def _heartbeat_loop(
    scope: Scope, job: dict[str, Any], lease_seconds: int,
    done: threading.Event,
) -> None:
    """Renew the lease until *done*; stop when ownership is lost."""
    interval = max(0.05, lease_seconds / 3)
    while not done.wait(interval):
        owned = renew_lease(
            scope, job["job_id"], job["attempts"], lease_seconds,
        )
        if not owned:
            logger.warning(
                "Job %s lost its lease mid-run", job["name"],
            )
            return


def _start_heartbeat(
    scope: Scope, job: dict[str, Any], lease_seconds: int,
    done: threading.Event,
) -> threading.Thread:
    """Start the lease-renewal thread in the caller's context."""
    ctx = contextvars.copy_context()
    beat = threading.Thread(
        target=ctx.run,
        args=(_heartbeat_loop, scope, job, lease_seconds, done),
        name="job-heartbeat", daemon=True,
    )
    beat.start()
    return beat


def _run_handler(
    scope: Scope, job: dict[str, Any], handler: Handler,
    lease_seconds: int,
) -> str:
    """Execute *handler* under lease heartbeat; return error text."""
    done = threading.Event()
    token = _current_job.set(job)
    beat = _start_heartbeat(scope, job, lease_seconds, done)
    try:
        handler(*job["args"], **job["kwargs"])
    except Exception as exc:
        logger.warning("Job %s failed: %s", job["name"], exc)
        return f"{type(exc).__name__}: {exc}"
    finally:
        done.set()
        beat.join(timeout=2)
        _current_job.reset(token)
    return ""


def run_once(
    scope: Scope, lease_seconds: int = LEASE_SECONDS,
) -> bool:
    """Claim and execute one due job; False when none was due."""
    job = claim_next(scope, lease_seconds)
    if job is None:
        return False
    handler = resolve_handler(job["name"])
    if handler is None:
        error = f"No handler: {job['name']}"
        finish(scope, job["job_id"], error, job["attempts"])
        return True
    error = _run_handler(scope, job, handler, lease_seconds)
    finish(scope, job["job_id"], error, job["attempts"])
    return True


class JobRunner:
    """Daemon thread draining due jobs through ``run_once``."""

    def __init__(
        self, scope: Scope = default_scope, poll_seconds: float = 1.0,
        lease_seconds: int = LEASE_SECONDS,
    ) -> None:
        """Bind the session scope, poll interval and job lease."""
        self._scope = scope
        self._poll_seconds = poll_seconds
        self._lease_seconds = lease_seconds
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def _loop(self) -> None:
        """Run due jobs back-to-back; wait when the queue is empty."""
        while not self._stop.is_set():
            try:
                worked = run_once(self._scope, self._lease_seconds)
            except Exception:
                logger.exception("Job runner iteration failed")
                worked = False
            if not worked:
                self._stop.wait(self._poll_seconds)

    def is_running(self) -> bool:
        """Return whether the worker thread is currently alive."""
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        """Start the worker thread (idempotent)."""
        if self.is_running():
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._loop, name="job-runner", daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        """Signal the worker thread to exit and join it."""
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None


def iter_handlers() -> Iterator[str]:
    """Yield registered handler names (diagnostics/tests)."""
    yield from sorted(HANDLERS)


__all__ = [
    "HANDLERS",
    "JobRunner",
    "Scope",
    "claim_next",
    "current_job",
    "default_scope",
    "enqueue",
    "finish",
    "iter_handlers",
    "list_jobs",
    "read_job",
    "register_handler",
    "renew_lease",
    "resolve_handler",
    "revoke",
    "run_once",
    "write_progress",
]
