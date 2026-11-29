"""Real-producer proof: random-chatbot generation in-process.

Drives the production path end to end on SQLite:
``dispatch.send_task`` (inprocess) -> ``job_runner.run_once``
-> the REAL ``run_random_chatbot_generation`` body (real
``randomize_character`` + real ``identity_fields`` mapping +
real row update), with only the external boundaries faked:
the identity LLM call, the Redis WS outbox, and the tenant
``session_scope`` redirected to the test engine. Also pins
the explicit ``self.retry`` mapping: transient failure
retries via job-queue attempts; exhaustion marks the row
failed in-body (no ghost ``generating`` row).
"""

from __future__ import annotations

import functools
from collections.abc import Callable

import pytest
import sqlalchemy as sa
from sqlite_substrate_helpers import engine_with, session_scope_on

from airunner_engine.database.models.background_job import (
    BackgroundJob,
)
from airunner_engine.database.models.chatbot import Chatbot
from airunner_engine.database.models.voice_settings import (
    VoiceSettings,
)
from airunner_engine.tasks import dispatch, job_progress, job_queue
from airunner_engine.tasks import job_runner
from projects.uwuchat.server.tasks import random_chatbot_tasks as rct

_IDENTITY = {
    "name": "Test Persona",
    "personality": "Friendly and curious",
    "backstory": "A short test backstory.",
    "greeting": "",
    "occupation": "Botanist",
}


def _scope_on(engine: sa.Engine) -> job_queue.Scope:
    """Return a zero-arg scope factory bound to *engine*."""
    return functools.partial(session_scope_on, engine)


def _placeholder(scope: job_queue.Scope) -> int:
    """Insert one generating placeholder row; return its id."""
    with scope() as session:
        row = Chatbot(
            botname="New Friend test00", name="New Friend test00",
            creation_status="generating",
        )
        session.add(row)
        session.flush()
        return int(row.id)


def _chatbot(scope: job_queue.Scope, chatbot_id: int) -> Chatbot:
    """Return the detached chatbot row for assertions."""
    with scope() as session:
        row = session.query(Chatbot).get(chatbot_id)
        assert row is not None
        session.expunge(row)
        return row


def _wire(
    monkeypatch: pytest.MonkeyPatch, scope: job_queue.Scope,
    events: list, llm,
) -> None:
    """Fake only the LLM/outbox/session external boundaries."""
    from airunner_engine.database import session as session_mod
    from projects.uwuchat.server import uwu_creation_event_store

    monkeypatch.setattr(rct, "invoke_identity_llm", llm)
    monkeypatch.setattr(session_mod, "session_scope", scope)
    monkeypatch.setattr(
        uwu_creation_event_store, "uwu_creation_events_append",
        events.append,
    )


def test_send_task_runs_real_generation_body(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """send_task -> run_once -> real body marks the row ready."""
    monkeypatch.setenv("AIRUNNER_TASK_RUNNER", "inprocess")
    events: list = []
    with engine_with(Chatbot, BackgroundJob, VoiceSettings) as engine:
        scope = _scope_on(engine)
        _wire(monkeypatch, scope, events, lambda p: dict(_IDENTITY))
        chatbot_id = _placeholder(scope)
        job_id = dispatch.send_task(
            rct.TASK_NAME, args=[chatbot_id, "tenant_t", 7],
            tenant_key="tenant_t", scope=scope,
        )
        handler = job_runner.resolve_handler(rct.TASK_NAME)
        assert handler is rct.run_random_chatbot_generation
        assert job_runner.run_once(scope) is True
        row = _chatbot(scope, chatbot_id)
        assert row.creation_status == "ready"
        assert row.name == "Test Persona"
        job = job_progress.read_job(scope, job_id)
        assert job is not None and job["status"] == "complete"
        assert events[0]["status"] == "ready"
        assert events[0]["chatbot_id"] == chatbot_id


def _make_due(scope: job_queue.Scope, job_id: str) -> None:
    """Clear one job's run_after so the retry is immediately due."""
    with scope() as session:
        row = job_queue.row_for(session, job_id)
        assert row is not None
        row.run_after = None


def _enqueue_generation(scope: job_queue.Scope) -> tuple[int, str]:
    """Create a placeholder and dispatch its generation job."""
    chatbot_id = _placeholder(scope)
    job_id = dispatch.send_task(
        rct.TASK_NAME, args=[chatbot_id, "tenant_t", 7],
        tenant_key="tenant_t", scope=scope,
    )
    return chatbot_id, job_id


def _flaky_llm(state: dict) -> Callable[[dict], dict]:
    """Return an LLM stub failing while ``state["fail"]`` holds."""

    def _llm(profile: dict) -> dict:
        if state["fail"]:
            raise RuntimeError("provider down")
        return dict(_IDENTITY)

    return _llm


def test_transient_failure_retries_via_queue_attempts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """LLM outage: queue retry (not self.retry), then ready."""
    monkeypatch.setenv("AIRUNNER_TASK_RUNNER", "inprocess")
    events: list = []
    state = {"fail": True}
    with engine_with(Chatbot, BackgroundJob, VoiceSettings) as engine:
        scope = _scope_on(engine)
        _wire(monkeypatch, scope, events, _flaky_llm(state))
        chatbot_id, job_id = _enqueue_generation(scope)
        assert job_runner.run_once(scope) is True
        job = job_progress.read_job(scope, job_id)
        assert job is not None and job["status"] == "pending"
        assert _chatbot(scope, chatbot_id).deleted is False
        assert events == []
        state["fail"] = False
        _make_due(scope, job_id)
        assert job_runner.run_once(scope) is True
        assert _chatbot(scope, chatbot_id).creation_status == "ready"


def test_offline_unavailable_terminal_via_real_store(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Node posture: real body fails typed via the real outbox.

    Offline gate + inprocess runner + SQLite: the real
    identity call refuses offline on the first attempt, the
    row is terminally failed (no retries, no ghost), and the
    terminal event lands in the in-process outbox — no Redis.
    """
    from projects.uwuchat.server import uwu_creation_event_store as store

    from airunner_engine.conf import settings
    from airunner_engine.database import session as session_mod

    monkeypatch.setenv("AIRUNNER_TASK_RUNNER", "inprocess")
    monkeypatch.setenv("AIRUNNER_OFFLINE_MODE", "1")
    monkeypatch.setenv("OPENROUTER_API_KEY", "present-but-gated")
    settings.invalidate()
    store.uwu_creation_events_drain()
    with engine_with(Chatbot, BackgroundJob, VoiceSettings) as engine:
        scope = _scope_on(engine)
        monkeypatch.setattr(session_mod, "session_scope", scope)
        chatbot_id, job_id = _enqueue_generation(scope)
        assert job_runner.run_once(scope) is True
        row = _chatbot(scope, chatbot_id)
        assert row.creation_status == "failed"
        assert row.deleted is True
        job = job_progress.read_job(scope, job_id)
        assert job is not None and job["status"] == "complete"
        drained = store.uwu_creation_events_drain()
        assert drained == [{
            "account_id": 7,
            "chatbot_id": chatbot_id,
            "status": "failed",
            "name": "",
            "greeting": "",
        }]
    settings.invalidate()


def test_exhaustion_marks_row_failed_without_ghost(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Final attempt: in-body terminal failure, job completes."""
    events: list = []

    def _llm(profile: dict) -> dict:
        raise RuntimeError("provider down")

    with engine_with(Chatbot, BackgroundJob, VoiceSettings) as engine:
        scope = _scope_on(engine)
        _wire(monkeypatch, scope, events, _llm)
        chatbot_id = _placeholder(scope)
        job_id = job_queue.enqueue(
            scope, rct.TASK_NAME,
            args=[chatbot_id, "tenant_t", 7], max_attempts=1,
        )
        assert job_runner.run_once(scope) is True
        row = _chatbot(scope, chatbot_id)
        assert row.creation_status == "failed"
        assert row.deleted is True
        job = job_progress.read_job(scope, job_id)
        assert job is not None and job["status"] == "complete"
        assert events[0]["status"] == "failed"
