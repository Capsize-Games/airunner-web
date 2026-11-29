"""Redis-less DEK source proof for in-process (Local Node) mode.

In-process: drives ``dispatch.send_task`` -> ``run_once`` ->
the REAL ``do_extract_knowledge`` with NO Redis fake supplying
data — the relay accessors are raising guards, so any Redis
touch fails the test. Only the model/invoke edges are faked.
The DEK reaches the invoke edge solely from the process cache
(``dek_cache``). An empty cache fails closed (body skips).
Celery branch: ``task_dek_scope`` still reads the Redis relay
(never the cache) and the producer still wrap+stores there.
"""

from __future__ import annotations

import functools
from typing import Any

import pytest
import sqlalchemy as sa
from sqlite_substrate_helpers import engine_with, session_scope_on

from airunner_engine.database.models.background_job import (
    BackgroundJob,
)
from airunner_engine.tasks import dispatch, job_progress, job_queue
from airunner_engine.tasks import job_runner, task_helpers
from airunner_engine.tasks import knowledge_tasks as kt
from airunner_engine.utils.crypto import dek_cache

_ACCOUNT = 7
_DEK = b"process-cache-dek"


class _FakeModel:
    """Chat-model double returning a bound marker."""

    model_name = "fake-model"

    def bind_tools(self, tools: Any) -> tuple[str, Any]:
        """Return a bound-model marker for *tools*."""
        return ("bound", tools)


def _scope_on(engine: sa.Engine) -> job_queue.Scope:
    """Return a zero-arg scope factory bound to *engine*."""
    return functools.partial(session_scope_on, engine)


def _no_redis(name: str) -> Any:
    """Build a guard failing the test if a relay accessor is hit."""

    def _guard(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError(f"Redis relay touched: {name}")

    return _guard


def _wire_guards(monkeypatch: pytest.MonkeyPatch) -> None:
    """Guard every relay accessor on both import surfaces."""
    from airunner_engine.tasks import redis_client

    for mod in (task_helpers, redis_client):
        for attr in (
            "dek_relay_store", "dek_relay_get",
            "dek_relay_get_and_delete",
        ):
            if hasattr(mod, attr):
                monkeypatch.setattr(mod, attr, _no_redis(attr))


def _wire_model(
    monkeypatch: pytest.MonkeyPatch, seen: list,
) -> None:
    """Fake only the model-resolution and invoke edges."""
    from airunner_engine.llm import knowledge_extractor as ke
    from airunner_engine.privacy import private_context as pc

    def _invoke(*args: Any, **kwargs: Any) -> None:
        seen.append(dek_cache.get_user_dek())

    monkeypatch.setattr(pc, "memory_model_access_enabled", lambda: True)
    monkeypatch.setattr(
        kt, "_resolve_extractor_chat_model", lambda: _FakeModel(),
    )
    monkeypatch.setattr(
        ke, "_make_extractor_tools", lambda bot: (["t"], {"t": 1}),
    )
    monkeypatch.setattr(ke, "_invoke_with_retry", _invoke)


def _run_extract(scope: job_queue.Scope) -> str:
    """Enqueue the real extract body and drain one job."""
    args = ["tenant_t", _ACCOUNT, 3, "hi", "hello", 9, "chain", ""]
    job_id = dispatch.send_task(
        kt.EXTRACT_KNOWLEDGE_TASK, args=args,
        tenant_key="tenant_t", queue="default", scope=scope,
    )
    assert job_runner.run_once(scope) is True
    return job_id


def test_extract_runs_from_process_cache_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cached DEK reaches the invoke edge; Redis never touched."""
    monkeypatch.setenv("AIRUNNER_TASK_RUNNER", "inprocess")
    _wire_guards(monkeypatch)
    seen: list = []
    _wire_model(monkeypatch, seen)
    dek_cache.cache_set(_ACCOUNT, _DEK)
    try:
        with engine_with(BackgroundJob) as engine:
            scope = _scope_on(engine)
            job_id = _run_extract(scope)
            job = job_progress.read_job(scope, job_id)
            assert job is not None and job["status"] == "complete"
    finally:
        dek_cache.cache_evict(_ACCOUNT)
    assert seen == [_DEK]


def test_extract_skips_when_process_cache_empty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No cached DEK fails closed: body skips, job completes."""
    monkeypatch.setenv("AIRUNNER_TASK_RUNNER", "inprocess")
    _wire_guards(monkeypatch)
    seen: list = []
    _wire_model(monkeypatch, seen)
    dek_cache.cache_evict(_ACCOUNT)
    with engine_with(BackgroundJob) as engine:
        scope = _scope_on(engine)
        job_id = _run_extract(scope)
        job = job_progress.read_job(scope, job_id)
        assert job is not None and job["status"] == "complete"
    assert seen == []


def test_producer_caches_current_dek_inprocess(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """schedule_extraction caches the request DEK; no relay write."""
    from airunner_engine.llm.knowledge_extractor import (
        schedule_extraction,
    )
    from airunner_engine.utils import network_retry

    monkeypatch.setenv("AIRUNNER_TASK_RUNNER", "inprocess")
    _wire_guards(monkeypatch)
    monkeypatch.setattr(network_retry, "is_api_exhausted", lambda: False)
    sent: list = []
    monkeypatch.setattr(
        dispatch, "send_task",
        lambda name, **k: sent.append(name) or "job-1",
    )
    dek_cache.cache_evict(_ACCOUNT)
    try:
        with dek_cache.dek_scope(_DEK):
            schedule_extraction(
                3, "u", "a", object(), tenant_key="tenant_t",
                conversation_id=9, call_chain_id="chain",
                account_id=_ACCOUNT,
            )
        assert dek_cache.cache_get(_ACCOUNT) == _DEK
    finally:
        dek_cache.cache_evict(_ACCOUNT)
    assert sent == [kt.EXTRACT_KNOWLEDGE_TASK]


def test_celery_scope_reads_relay_not_cache(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Celery mode: read-once relay read, cache never consulted."""
    monkeypatch.delenv("AIRUNNER_TASK_RUNNER", raising=False)
    calls: list = []
    monkeypatch.setattr(
        task_helpers, "dek_relay_get_and_delete",
        lambda account: calls.append(account) or "wrapped-x",
    )
    monkeypatch.setattr(
        task_helpers, "unwrap_dek_from_relay",
        lambda wrapped: b"relay-dek",
    )
    monkeypatch.setattr(
        dek_cache, "cache_get", _no_redis("cache_get"),
    )
    with task_helpers.task_dek_scope("tenant_t", _ACCOUNT) as dek:
        assert dek == b"relay-dek"
        assert dek_cache.get_user_dek() == b"relay-dek"
    assert calls == [_ACCOUNT]


def test_celery_scope_peek_and_empty_relay(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Celery peek uses the non-deleting read; empty yields None."""
    monkeypatch.delenv("AIRUNNER_TASK_RUNNER", raising=False)
    monkeypatch.setattr(
        task_helpers, "dek_relay_get", lambda account: None,
    )
    monkeypatch.setattr(
        task_helpers, "dek_relay_get_and_delete",
        _no_redis("get_and_delete"),
    )
    scope = task_helpers.task_dek_scope(
        "tenant_t", _ACCOUNT, peek=True,
    )
    with scope as dek:
        assert dek is None


def test_celery_producer_stores_wrapped_relay(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Celery mode: producer wraps the request DEK into the relay."""
    monkeypatch.delenv("AIRUNNER_TASK_RUNNER", raising=False)
    stored: list = []
    monkeypatch.setattr(
        task_helpers, "wrap_dek_for_relay", lambda dek: "wrapped-x",
    )
    monkeypatch.setattr(
        task_helpers, "dek_relay_store",
        lambda account, wrapped: stored.append((account, wrapped)),
    )
    with dek_cache.dek_scope(_DEK):
        task_helpers.relay_current_dek(_ACCOUNT)
    assert stored == [(_ACCOUNT, "wrapped-x")]
