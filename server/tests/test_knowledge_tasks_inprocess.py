"""Real-producer proof: knowledge/interjection in-process.

Drives ``dispatch.send_task`` (inprocess) -> ``run_once`` ->
the REAL ``do_extract_knowledge`` / ``do_run_interjection``
bodies, faking only the edges the random-chatbot proof
fakes: the chat-model resolution + LLM invoke, the Redis
DEK relay scope (preserved verbatim in the bodies), and
the memory-egress gate. Also pins the new dispatch options
(``countdown`` defers, ``task_id`` dedupes, Celery branch
passes options literally and only when set) and both
producers' rewiring through dispatch.
"""

from __future__ import annotations

import functools
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any, Iterator

import pytest
import sqlalchemy as sa
from sqlite_substrate_helpers import engine_with, session_scope_on

from airunner_engine.database.models.background_job import (
    BackgroundJob,
)
from airunner_engine.tasks import dispatch, job_queue, job_runner
from airunner_engine.tasks import knowledge_tasks as kt


class _FakeModel:
    """Chat-model double recording ``bind_tools`` calls."""

    model_name = "fake-model"

    def __init__(self) -> None:
        """Start with no recorded tool binding."""
        self.bound_tools: Any = None

    def bind_tools(self, tools: Any) -> tuple[str, Any]:
        """Record *tools* and return a bound-model marker."""
        self.bound_tools = tools
        return ("bound", tools)


def _scope_on(engine: sa.Engine) -> job_queue.Scope:
    """Return a zero-arg scope factory bound to *engine*."""
    return functools.partial(session_scope_on, engine)


def _wire(monkeypatch: pytest.MonkeyPatch, calls: list) -> _FakeModel:
    """Fake only the LLM/DEK-relay/gate external boundaries."""
    from airunner_engine.llm import interjection_engine as ie
    from airunner_engine.llm import knowledge_extractor as ke
    from airunner_engine.privacy import private_context as pc
    from airunner_engine.tasks import task_helpers

    model = _FakeModel()

    @contextmanager
    def _dek_scope(
        tenant_key: str, account_id: int,
    ) -> Iterator[bytes]:
        calls.append(("dek", tenant_key, account_id))
        yield b"dek"

    monkeypatch.setattr(task_helpers, "task_dek_scope", _dek_scope)
    monkeypatch.setattr(pc, "memory_model_access_enabled", lambda: True)
    monkeypatch.setattr(kt, "_resolve_extractor_chat_model", lambda: model)
    monkeypatch.setattr(kt, "_resolve_interjection_chat_model", lambda: model)
    monkeypatch.setattr(
        ke, "_make_extractor_tools", lambda bot: (["t"], {"t": 1}),
    )
    monkeypatch.setattr(
        ke, "_invoke_with_retry",
        lambda *a, **k: calls.append(("invoke", a, k)),
    )
    monkeypatch.setattr(
        ie, "_generate_and_persist",
        lambda *a: calls.append(("generate", a)),
    )
    return model


def test_extract_body_runs_via_inprocess(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """task_id dedupes; run_once executes the real body once."""
    monkeypatch.setenv("AIRUNNER_TASK_RUNNER", "inprocess")
    calls: list = []
    model = _wire(monkeypatch, calls)
    args = ["tenant_t", 7, 3, "hi", "hello", 9, "chain", "src"]
    with engine_with(BackgroundJob) as engine:
        scope = _scope_on(engine)
        first = dispatch.send_task(
            kt.EXTRACT_KNOWLEDGE_TASK, args=args, tenant_key="tenant_t",
            queue="default", task_id="extract-9", scope=scope,
        )
        second = dispatch.send_task(
            kt.EXTRACT_KNOWLEDGE_TASK, args=args, task_id="extract-9",
            scope=scope,
        )
        assert second == first
        handler = job_runner.resolve_handler(kt.EXTRACT_KNOWLEDGE_TASK)
        assert handler is kt.do_extract_knowledge
        assert job_runner.run_once(scope) is True
        assert job_runner.run_once(scope) is False
    assert model.bound_tools == ["t"]
    names = [c[0] for c in calls]
    assert names == ["dek", "invoke"]
    assert calls[1][1][0] == 3
    assert calls[1][2]["grounding_sources"] == "src"


def _make_due(scope: job_queue.Scope, job_id: str) -> None:
    """Clear one job's run_after so it is immediately due."""
    with scope() as session:
        row = job_queue.row_for(session, job_id)
        assert row is not None
        row.run_after = None


def test_interjection_countdown_defers_claim(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """countdown maps to run_after: not claimable until due."""
    monkeypatch.setenv("AIRUNNER_TASK_RUNNER", "inprocess")
    calls: list = []
    _wire(monkeypatch, calls)
    with engine_with(BackgroundJob) as engine:
        scope = _scope_on(engine)
        job_id = dispatch.send_task(
            kt.RUN_INTERJECTION_TASK, args=["tenant_t", 7, 3],
            tenant_key="tenant_t", queue="default",
            countdown=3600, scope=scope,
        )
        handler = job_runner.resolve_handler(kt.RUN_INTERJECTION_TASK)
        assert handler is kt.do_run_interjection
        assert job_runner.run_once(scope) is False
        assert calls == []
        _make_due(scope, job_id)
        assert job_runner.run_once(scope) is True
    assert [c[0] for c in calls] == ["dek", "generate"]
    assert calls[1][1][0] == 3
    assert calls[1][1][2] == 7


def test_celery_branch_options_are_literal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Celery: unset options stay off the call; set ones pass."""
    from airunner_engine.tasks import celery_app

    monkeypatch.delenv("AIRUNNER_TASK_RUNNER", raising=False)
    seen: list = []

    def _send(name: str, **kwargs: Any) -> SimpleNamespace:
        seen.append((name, kwargs))
        return SimpleNamespace(id="celery-1")

    monkeypatch.setattr(celery_app.app, "send_task", _send)
    assert dispatch.send_task("some.task", args=[1]) == "celery-1"
    assert seen[0] == ("some.task", {"args": [1], "kwargs": None})
    dispatch.send_task(
        "some.task", args=[2], queue="default", countdown=42,
        task_id="tid-1",
    )
    assert seen[1][1]["queue"] == "default"
    assert seen[1][1]["countdown"] == 42
    assert seen[1][1]["task_id"] == "tid-1"


def _capture_dispatch(
    monkeypatch: pytest.MonkeyPatch, sent: list,
) -> None:
    """Fake producer edges: no DEK relay write, capture sends."""
    from airunner_engine.utils.crypto import dek_cache
    from airunner_engine.utils import network_retry

    monkeypatch.setattr(network_retry, "is_api_exhausted", lambda: False)
    monkeypatch.setattr(dek_cache, "get_user_dek", lambda: None)
    monkeypatch.setattr(
        dispatch, "send_task",
        lambda name, **k: sent.append((name, k)) or "job-1",
    )


def test_extraction_producer_uses_dispatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """schedule_extraction enqueues via dispatch, queue default."""
    from airunner_engine.llm.knowledge_extractor import (
        schedule_extraction,
    )

    sent: list = []
    _capture_dispatch(monkeypatch, sent)
    schedule_extraction(
        3, "u", "a", object(), tenant_key="tenant_t",
        conversation_id=9, call_chain_id="chain", account_id=7,
        grounding_sources="src",
    )
    assert sent[0][0] == kt.EXTRACT_KNOWLEDGE_TASK
    assert sent[0][1]["queue"] == "default"
    assert sent[0][1]["tenant_key"] == "tenant_t"
    assert sent[0][1]["args"] == [
        "tenant_t", 7, 3, "u", "a", 9, "chain", "src",
    ]


def test_interjection_producer_uses_dispatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """schedule_interjection passes queue + countdown to dispatch."""
    from airunner_engine.data import tenant
    from airunner_engine.llm import interjection_engine as ie

    sent: list = []
    _capture_dispatch(monkeypatch, sent)
    monkeypatch.setattr(tenant, "get_account_id", lambda: 7)
    monkeypatch.setattr(ie.random, "random", lambda: 0.0)
    monkeypatch.setattr(ie.random, "randint", lambda a, b: 42)
    ie.schedule_interjection(3, object(), tenant_key="tenant_t")
    assert sent[0][0] == kt.RUN_INTERJECTION_TASK
    assert sent[0][1]["queue"] == "default"
    assert sent[0][1]["countdown"] == 42
    assert sent[0][1]["args"] == ["tenant_t", 7, 3]
