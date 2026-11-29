"""Celery application skeleton for airunner background tasks.

Centralized task-routing and queue definitions mirror fastsearch's
proven per-queue isolation pattern, but with explicit resource
limits and per-environment configuration via env vars.
"""

from __future__ import annotations

import os

from celery import Celery

from airunner_engine.extensions import celery_contributions

# -- Config from environment ------------------------------------------------

_BROKER_URL = os.environ.get(
    "AIRUNNER_CELERY_BROKER_URL",
    "redis://airunner-redis:6379/0",
)
_RESULT_BACKEND_URL = os.environ.get(
    "AIRUNNER_CELERY_RESULT_BACKEND_URL",
    "redis://airunner-redis:6379/1",
)

# -- Task module registration ------------------------------------------------


def _task_include_list() -> list[str]:
    """Return the dotted module paths every worker must import.

    A Celery ``@app.task`` decorator only registers the task when its
    module is actually imported. ``celery -A ... worker`` imports only
    this module (plus whatever it imports at module level), so without
    an explicit ``include=``, task modules that nothing else imports
    are silently unregistered — ``apply_async()`` still enqueues the
    message, but no worker has a handler for it and the task never
    runs.

    The engine contributes its own modules; everything else comes from
    the enabled extensions, so the engine never names a product's task
    modules (plan phase 1).
    """
    modules = [
        "airunner_engine.tasks.download_tasks",
        "airunner_engine.tasks.rag_tasks",
        "airunner_engine.tasks.knowledge_tasks",
    ]
    modules.extend(celery_contributions.task_modules())
    return modules


def _task_routes() -> dict:
    """Return the engine's task routes merged with the extensions'.

    A task family with no route falls through to Celery's built-in
    default queue name ("celery"), which no worker in this stack
    listens on ("-Q default,downloads[,sync]") — the broker accepts the
    message and it then silently never runs. Verified live 2026-08-20.
    """
    routes = {
        # Email sync: dedicated queue so one user's large mailbox
        # backfill cannot starve everyone else's quick tasks.
        "airunner_engine.tasks.email_tasks.*": {"queue": "sync"},
        # Download jobs: isolated queue so model/file downloads don't
        # block short-lived tasks.
        "airunner_engine.tasks.download_tasks.*": {
            "queue": "downloads",
        },
        # Everything else (RAG, knowledge extraction, curiosity,
        # interjection) → default queue.
        "airunner_engine.tasks.rag_tasks.*": {"queue": "default"},
        "airunner_engine.tasks.knowledge_tasks.*": {"queue": "default"},
    }
    routes.update(celery_contributions.task_routes())
    return routes


# -- Celery app -------------------------------------------------------------

app = Celery(
    "airunner",
    broker=_BROKER_URL,
    backend=_RESULT_BACKEND_URL,
    include=_task_include_list(),
)

# Standard config.  These can be overridden via env in the worker
# compose service's ``command:`` or ``environment:`` sections.
app.conf.update(
    # Timezone for Beat schedules and task timestamps.
    timezone="UTC",
    enable_utc=True,
    # Acknowledge tasks only after execution, not on receipt, so a
    # worker crash re-queues in-flight work (at-most-once delivery
    # would silently drop it).
    task_acks_late=True,
    # Limit the number of un-acked tasks per worker prefetch so one
    # slow task cannot starve other workers.
    worker_prefetch_multiplier=1,
    # Explicit task routing — the engine's own families plus
    # whatever the enabled extensions contribute.
    task_routes=_task_routes(),
    # Worker concurrency — override via AIRUNNER_CELERY_CONCURRENCY env.
    worker_concurrency=int(
        os.environ.get("AIRUNNER_CELERY_CONCURRENCY", "2"),
    ),
    # Result expiry: keep task results for 1 hour (debugging only).
    result_expires=3600,
    # Beat schedule: populated dynamically at worker-import time via
    # ``_build_beat_schedule()`` so an extension's periodic tasks can
    # register without the engine naming them.
    beat_schedule={},
)

# -- Queue isolation config (applied per-queue at worker startup) -----------

# Per-queue concurrency overrides (default worker handles all queues
# with the global worker_concurrency, but the sync-dedicated worker
# service overrides this via ``-c`` on its command line).
app.conf.task_queue_max_priority = 10
app.conf.task_default_priority = 5


def _build_beat_schedule() -> dict:
    """Return the Celery Beat schedule contributed by extensions.

    An empty schedule means every periodic task silently never runs;
    the aggregator logs loudly when an extension fails to build its own
    (this exact failure mode hid a real outage until a live session
    just never left "running").
    """
    return celery_contributions.beat_schedule()


# Freeze the schedule when this module is first loaded in a Beat
# process.  In a plain worker process this is harmless — the dict
# is consulted only by the Beat scheduler.
_app_schedule = _build_beat_schedule()
if _app_schedule:
    app.conf.beat_schedule = _app_schedule
