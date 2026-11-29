"""Regression test: the Celery Beat schedule must not silently end up
empty.

Found live while dogfooding UwUChat's code mode: a launched
headlesscode session never left "running" because
``_build_beat_schedule()``'s import path
(``projects.{project}.server.periodic_tasks``) didn't match where
periodic_tasks.py actually lives
(``projects.uwuchat.server.tasks.periodic_tasks``) — the mismatch was
swallowed by a bare ``except ImportError: pass``, so beat_schedule
silently stayed ``{}`` and NOTHING periodic (email sync, headlesscode
polling) ever ran, in any deployment.

The schedule now comes from the extensions rather than from an
``AIRUNNER_PROJECT`` lookup (plans/repo-separation.md phase 1), so
these assert the same guarantees through the extension path. The
failure mode they guard against is unchanged: an empty schedule is
indistinguishable at runtime from a working one until something never
happens.
"""

from __future__ import annotations

import pytest

from airunner_engine.extensions import celery_contributions
from airunner_engine.extensions import loader as loader_module
from airunner_engine.tasks.celery_app import _build_beat_schedule
from projects.uwuchat.config import UwuchatExtension


@pytest.fixture
def with_extensions(monkeypatch):
    """Install an explicit set of extension configs."""

    def _install(*configs):
        loader = loader_module.ExtensionLoader()
        loader.configs = {c.name: c for c in configs}
        monkeypatch.setattr(loader, "load", lambda: loader.configs)
        monkeypatch.setattr(
            celery_contributions, "get_loader", lambda: loader
        )

    return _install


def test_uwuchat_beat_schedule_is_not_empty(with_extensions) -> None:
    with_extensions(UwuchatExtension())
    schedule = _build_beat_schedule()
    assert schedule, (
        "beat_schedule is empty — periodic_tasks.py failed to import "
        "(see this module's docstring for the exact bug this catches)"
    )


def test_uwuchat_beat_schedule_has_headlesscode_poll_entry(
    with_extensions,
) -> None:
    with_extensions(UwuchatExtension())
    schedule = _build_beat_schedule()
    assert "poll-headlesscode-running-sessions" in schedule
    entry = schedule["poll-headlesscode-running-sessions"]
    assert entry["task"] == (
        "projects.uwuchat.server.tasks.headlesscode_poll_tasks."
        "trigger_headlesscode_session_polling"
    )


def test_uwuchat_beat_schedule_has_email_sync_entry(
    with_extensions,
) -> None:
    with_extensions(UwuchatExtension())
    schedule = _build_beat_schedule()
    assert "trigger-email-sync-all-tenants" in schedule


def test_no_extensions_returns_empty_schedule(with_extensions) -> None:
    """The engine alone schedules nothing periodic."""
    with_extensions()
    assert _build_beat_schedule() == {}
