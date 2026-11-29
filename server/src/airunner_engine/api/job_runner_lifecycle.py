"""In-process job-runner startup/shutdown for the API server.

The ``JobRunner`` thread exists only on the Local Node
path: ``start_job_runner`` returns ``None`` (and starts
nothing) unless ``AIRUNNER_TASK_RUNNER=inprocess`` selects
the in-DB backend, so the hosted Celery deployment is
untouched. Split out of ``api/server.py`` for the file-size
limit; ``lifespan`` there calls these two functions.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI

from airunner_engine.tasks.dispatch import inprocess_enabled
from airunner_engine.tasks.job_queue import Scope, default_scope
from airunner_engine.tasks.job_runner import JobRunner

logger = logging.getLogger(__name__)


def start_job_runner(
    app: FastAPI, scope: Scope = default_scope,
) -> JobRunner | None:
    """Start the job runner when in-process mode is selected.

    Returns the started runner (also stored on
    ``app.state.job_runner``), or ``None`` on the hosted
    Celery path. Idempotent per app instance.
    """
    if not inprocess_enabled():
        return None
    existing = getattr(app.state, "job_runner", None)
    if existing is not None and existing.is_running():
        return existing
    runner = JobRunner(scope=scope)
    runner.start()
    app.state.job_runner = runner
    logger.info("In-process job runner started")
    return runner


def stop_job_runner(app: FastAPI) -> None:
    """Stop the app's job runner when one was started."""
    runner = getattr(app.state, "job_runner", None)
    if runner is None:
        return
    runner.stop()
    app.state.job_runner = None
    logger.info("In-process job runner stopped")


__all__ = ["start_job_runner", "stop_job_runner"]
