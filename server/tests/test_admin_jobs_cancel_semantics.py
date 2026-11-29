"""Hosted-behavior proofs for the RPC admin job cancel.

Regression pinned here: the pre-dispatch handler revoked
inside a ``try`` (broker failure -> 500 dict) and deleted
the Redis progress hash *after* it (delete failure
propagates as an exception). Routing both through one
``revoke_task(delete_progress=True)`` call inside the
``try`` turned delete failures into 500 dicts. These tests
drive the real route handler with the dispatch seam faked
and assert the original placement/semantics.
"""

from __future__ import annotations

import asyncio

import pytest

from projects.uwuchat.server.routes import admin_jobs_routes


def _cancel(
    monkeypatch: pytest.MonkeyPatch, revoke, delete,
) -> dict:
    """Run the real RPC cancel handler with faked dispatch."""
    from airunner_engine.tasks import dispatch

    monkeypatch.setattr(
        admin_jobs_routes, "_require_superuser_rpc",
        lambda ws: 1,
    )
    monkeypatch.setattr(
        admin_jobs_routes, "plane_emit", lambda *a: None,
    )
    monkeypatch.setattr(dispatch, "revoke_task", revoke)
    monkeypatch.setattr(dispatch, "delete_job_progress", delete)
    return asyncio.run(admin_jobs_routes._rpc_admin_cancel_job(
        {}, {"job_id": "job-1"}, object(),
    ))


def test_revoke_failure_is_500_and_skips_delete(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Broker failure -> 500 dict; progress delete never runs."""
    deleted: list = []

    def _revoke(job_id: str) -> bool:
        raise RuntimeError("broker down")

    result = _cancel(
        monkeypatch, _revoke, lambda j: deleted.append(j),
    )
    assert result["status"] == 500
    assert "broker down" in result["body"]["error"]
    assert deleted == []


def test_delete_failure_propagates_after_revoke(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Delete failure raises (literal hosted behavior)."""
    revoked: list = []

    def _delete(job_id: str) -> None:
        raise RuntimeError("redis down")

    with pytest.raises(RuntimeError, match="redis down"):
        _cancel(
            monkeypatch,
            lambda j: revoked.append(j) or True, _delete,
        )
    assert revoked == ["job-1"]


def test_success_revokes_then_deletes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Happy path: revoke, then delete, then 200 cancelled."""
    order: list = []
    result = _cancel(
        monkeypatch,
        lambda j: order.append(("revoke", j)) or True,
        lambda j: order.append(("delete", j)),
    )
    assert result == {
        "status": 200, "body": {"cancelled": "job-1"},
    }
    assert order == [("revoke", "job-1"), ("delete", "job-1")]
