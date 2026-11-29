"""Real-body proof: headlesscode launch + GPU switch in-process.

Drives ``dispatch.send_task`` (inprocess) -> ``run_once`` ->
the REAL ``run_launch_headlesscode_session`` /
``run_code_mode_gpu_switch`` bodies. Launch fakes only the
dashboard HTTP, the DB session scope and the card append; the
in-process launch marker is real and its Redis accessor is a
raising guard (no Redis on the node), proving retry recovery
without Redis. GPU switch fakes only the daemon edge and pins
the queue-attempts retry mapping (transient -> retry; final
attempt -> in-body terminal error).
"""

from __future__ import annotations

import contextlib
import functools
import uuid
from types import SimpleNamespace
from typing import Any, Iterator

import pytest
import sqlalchemy as sa
from sqlite_substrate_helpers import engine_with, session_scope_on

from airunner_engine.database.models.background_job import (
    BackgroundJob,
)
from airunner_engine.tasks import dispatch, job_progress, job_queue
from airunner_engine.tasks import job_runner
from projects.uwuchat.server.tasks import gpu_inference_tasks as gpu
from projects.uwuchat.server.tasks import headlesscode_tasks as ht

_RESPONSE = {"sessionId": "hc-abc123", "mode": "code"}


def _scope_on(engine: sa.Engine) -> job_queue.Scope:
    """Return a zero-arg scope factory bound to *engine*."""
    return functools.partial(session_scope_on, engine)


def _make_due(scope: job_queue.Scope, job_id: str) -> None:
    """Clear one job's run_after so a retry is immediately due."""
    with scope() as session:
        row = job_queue.row_for(session, job_id)
        assert row is not None
        row.run_after = None


class _FakeQuery:
    """Query stub whose ``get`` returns a fixed project."""

    def __init__(self, project: Any) -> None:
        self._project = project

    def get(self, pk: int) -> Any:
        return self._project


class _FakeSession:
    """Session stub capturing added rows, serving one project."""

    def __init__(self, project: Any) -> None:
        self._project = project
        self.added: list = []

    def query(self, cls: Any) -> _FakeQuery:
        return _FakeQuery(self._project)

    def add(self, row: Any) -> None:
        self.added.append(row)

    def commit(self) -> None:
        pass


def _wire_launch(
    monkeypatch: pytest.MonkeyPatch, fake: _FakeSession,
) -> tuple[list, list]:
    """Fake dashboard/session/card edges; guard marker Redis."""
    import airunner_engine.database.session as session_mod

    import projects.uwuchat.server.headlesscode_client as hc
    from projects.uwuchat.server.tasks import (
        headlesscode_launch_marker as marker,
    )

    started: list = []
    cards: list = []

    async def _start_session(**kwargs: Any) -> dict:
        started.append(kwargs)
        return dict(_RESPONSE)

    @contextlib.contextmanager
    def _session_scope() -> Iterator[_FakeSession]:
        yield fake

    def _no_redis() -> Any:
        raise AssertionError("Redis touched in in-process mode")

    monkeypatch.setattr(hc, "start_session", _start_session)
    monkeypatch.setattr(session_mod, "session_scope", _session_scope)
    monkeypatch.setattr(marker, "cache_redis", _no_redis)
    monkeypatch.setattr(
        ht, "append_session_card_entry",
        lambda *a: cards.append(a),
    )
    return started, cards


def _launch_args(idem_key: str) -> list:
    """Return launch args in the producer's positional order."""
    return [
        11, 3, "fix the login bug", "code", "tenant_t", 42,
        idem_key, None, "acme-web",
    ]


def test_launch_runs_and_recovers_without_redis(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real body persists a row; a retry reuses the marker."""
    monkeypatch.setenv("AIRUNNER_TASK_RUNNER", "inprocess")
    project = SimpleNamespace(
        id=11, deleted=False, workspace_root="/srv/acme",
    )
    fake = _FakeSession(project)
    started, cards = _wire_launch(monkeypatch, fake)
    idem_key = f"idem-{uuid.uuid4().hex}"
    handler = job_runner.resolve_handler(ht.LAUNCH_TASK)
    assert handler is ht.run_launch_headlesscode_session
    with engine_with(BackgroundJob) as engine:
        scope = _scope_on(engine)
        for _ in range(2):
            job_id = dispatch.send_task(
                ht.LAUNCH_TASK, args=_launch_args(idem_key),
                tenant_key="tenant_t", scope=scope,
            )
            assert job_runner.run_once(scope) is True
            job = job_progress.read_job(scope, job_id)
            assert job is not None and job["status"] == "complete"
    assert len(started) == 1  # second run recovered, no relaunch
    assert len(fake.added) == 2
    assert fake.added[0].headlesscode_session_id == "hc-abc123"
    assert fake.added[0].status == "running"
    assert len(cards) == 2


def _wire_gpu(
    monkeypatch: pytest.MonkeyPatch, apply_fn: Any,
) -> None:
    """Fake only the GPU daemon edge."""
    from projects.uwuchat.server import gpu_inference_mode as gim

    monkeypatch.setattr(gim, "apply_code_mode", apply_fn)
    monkeypatch.setattr(
        gim, "current_mode_description", lambda: "test-mode",
    )


def test_gpu_switch_ok_via_inprocess(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """send_task -> run_once applies the switch once."""
    monkeypatch.setenv("AIRUNNER_TASK_RUNNER", "inprocess")
    calls: list = []
    _wire_gpu(monkeypatch, lambda e: calls.append(e) or True)
    handler = job_runner.resolve_handler(gpu.TASK_NAME)
    assert handler is gpu.run_code_mode_gpu_switch
    with engine_with(BackgroundJob) as engine:
        scope = _scope_on(engine)
        job_id = dispatch.send_task(
            gpu.TASK_NAME, args=[True], scope=scope,
        )
        assert job_runner.run_once(scope) is True
        job = job_progress.read_job(scope, job_id)
        assert job is not None and job["status"] == "complete"
    assert calls == [True]


def test_gpu_unreachable_retries_then_terminal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """False return: queue retry, final attempt errors in-body."""
    calls: list = []
    _wire_gpu(monkeypatch, lambda e: calls.append(e) or False)
    with engine_with(BackgroundJob) as engine:
        scope = _scope_on(engine)
        job_id = job_queue.enqueue(
            scope, gpu.TASK_NAME, args=[True], max_attempts=2,
        )
        assert job_runner.run_once(scope) is True
        job = job_progress.read_job(scope, job_id)
        assert job is not None and job["status"] == "pending"
        _make_due(scope, job_id)
        assert job_runner.run_once(scope) is True
        job = job_progress.read_job(scope, job_id)
        assert job is not None and job["status"] == "complete"
    assert calls == [True, True]


def test_gpu_exception_retries_via_queue_attempts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Daemon exception: queue retry (not self.retry), then ok."""
    monkeypatch.setenv("AIRUNNER_TASK_RUNNER", "inprocess")
    state = {"fail": True}

    def _apply(enabled: bool) -> bool:
        if state["fail"]:
            raise RuntimeError("docker down")
        return True

    _wire_gpu(monkeypatch, _apply)
    with engine_with(BackgroundJob) as engine:
        scope = _scope_on(engine)
        job_id = dispatch.send_task(
            gpu.TASK_NAME, args=[False], scope=scope,
        )
        assert job_runner.run_once(scope) is True
        job = job_progress.read_job(scope, job_id)
        assert job is not None and job["status"] == "pending"
        state["fail"] = False
        _make_due(scope, job_id)
        assert job_runner.run_once(scope) is True
        job = job_progress.read_job(scope, job_id)
        assert job is not None and job["status"] == "complete"
