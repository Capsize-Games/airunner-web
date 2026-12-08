"""Tests for the generic ``resource_changed`` delta broadcast.

Character and message mutations must reach the authenticated web and
desktop clients without a manual refresh. The settings resource store
broadcasts an account-scoped ``resource_changed`` event (IDs only) on
every committed mutation; clients apply the delta by ID and fall back
to a full refetch on mismatch.
"""
from __future__ import annotations

import inspect


def test_event_registered_and_account_scoped() -> None:
    """``resource_changed`` is a subscribed, account-scoped type."""
    from airunner_engine.api.routes.events_rpc import (
        _ACCOUNT_SCOPED_EVENTS,
        ALL_EVENTS,
        EVENT_RESOURCE_CHANGED,
    )

    assert EVENT_RESOURCE_CHANGED == "resource_changed"
    assert EVENT_RESOURCE_CHANGED in ALL_EVENTS
    assert EVENT_RESOURCE_CHANGED in _ACCOUNT_SCOPED_EVENTS


def test_mutation_paths_broadcast() -> None:
    """Update, delete, reset-defaults, and make-current all notify."""
    from airunner_engine.api.routes.rpc_settings import _crud

    source = inspect.getsource(_crud)
    for fn in (
        "_rpc_settings_update_by_id",
        "_rpc_settings_delete",
        "_rpc_settings_reset_defaults",
        "_rpc_settings_make_current",
    ):
        start = source.find(f"async def {fn}")
        assert start != -1, fn
        nxt = source.find("async def ", start + 1)
        body = source[start:nxt if nxt != -1 else len(source)]
        assert "_broadcast_resource_changed(" in body, fn


def test_delete_marks_deleted_true() -> None:
    """Deletes broadcast ``deleted=True``; writes use ``False``."""
    from airunner_engine.api.routes.rpc_settings import _crud

    source = inspect.getsource(_crud)
    start = source.find("async def _rpc_settings_delete")
    nxt = source.find("async def ", start + 1)
    body = source[start:nxt]
    assert "deleted=True" in body


def test_broadcast_payload_is_account_scoped_ids_only(
    monkeypatch,
) -> None:
    """The helper emits IDs (never records) to the owning account."""
    from airunner_engine.api.routes.rpc_settings import _crud

    captured: dict = {}

    class _Bus:
        def broadcast(self, event_type, data, **kw) -> None:
            captured["event_type"] = event_type
            captured["data"] = data
            captured.update(kw)

    monkeypatch.setattr(_crud, "WsEventBus", _Bus)
    _crud._broadcast_resource_changed(
        {"ws": None}, "Chatbot", 7, deleted=False
    )
    assert captured["event_type"] == "resource_changed"
    assert captured["data"] == {
        "resource": "Chatbot",
        "id": 7,
        "deleted": False,
    }
    assert captured["account_id"] is None


def test_broadcast_failure_never_breaks_rpc(monkeypatch) -> None:
    """A dead bus must not fail the already-committed mutation."""
    from airunner_engine.api.routes.rpc_settings import _crud

    class _DeadBus:
        def broadcast(self, *args, **kwargs) -> None:
            raise RuntimeError("bus down")

    monkeypatch.setattr(_crud, "WsEventBus", _DeadBus)
    _crud._broadcast_resource_changed(
        {"ws": None}, "Chatbot", 7, deleted=True
    )


def _fake_table(events_log: list[str], *, fail_commit: bool = False):
    """Build a minimal table stub recording transaction exit vs broadcast."""
    row = type("Row", (), {"id": 7, "avatar_emoji": "old"})()

    class _Query:
        def get(self, _pk: int):
            return row

    class _Tx:
        def __enter__(self):
            events_log.append("tx_enter")
            return self

        def __exit__(self, exc_type, _exc, _tb):
            if fail_commit:
                events_log.append("tx_rollback")
                raise RuntimeError("commit failed")
            events_log.append("tx_commit")
            return False

        def query(self, _tbl):
            return _Query()

    class _Objects:
        def transaction(self):
            return _Tx()

    return type("Table", (), {"objects": _Objects()})()


async def test_update_broadcasts_after_transaction_commits(
    monkeypatch,
) -> None:
    """Update RPC must broadcast only AFTER DB transaction commits."""
    from airunner_engine.api.routes.rpc_settings import _crud

    events_log: list[str] = []
    monkeypatch.setattr(_crud._pkg, "_settings_auth", lambda _kw: 1)
    monkeypatch.setattr(
        _crud, "resource_store_table", lambda _n: _fake_table(events_log)
    )
    monkeypatch.setattr(
        _crud, "_check_guard_ownership", lambda *a, **k: None
    )
    monkeypatch.setattr(
        _crud, "_sanitize_for_resource", lambda _n, _i, v, **_k: v
    )
    monkeypatch.setattr(_crud, "_record_from_item", lambda _i: {"id": 7})
    monkeypatch.setattr(_crud, "_apply_read_filter", lambda _n, r, _w: r)
    monkeypatch.setattr(
        _crud,
        "_broadcast_resource_changed",
        lambda *_a, **_k: events_log.append("broadcast"),
    )

    resp = await _crud._rpc_settings_update_by_id(
        {"values": {"avatar_emoji": "new"}},
        path_params={"name": "AppSettings", "resource_id": "7"},
    )
    assert resp["status"] == 200
    assert events_log == ["tx_enter", "tx_commit", "broadcast"]


async def test_update_does_not_broadcast_when_commit_fails(
    monkeypatch,
) -> None:
    """A failed transaction commit must never emit a broadcast."""
    from airunner_engine.api.routes.rpc_settings import _crud

    events_log: list[str] = []
    monkeypatch.setattr(_crud._pkg, "_settings_auth", lambda _kw: 1)
    monkeypatch.setattr(
        _crud,
        "resource_store_table",
        lambda _n: _fake_table(events_log, fail_commit=True),
    )
    monkeypatch.setattr(
        _crud, "_check_guard_ownership", lambda *a, **k: None
    )
    monkeypatch.setattr(
        _crud, "_sanitize_for_resource", lambda _n, _i, v, **_k: v
    )
    monkeypatch.setattr(_crud, "_record_from_item", lambda _i: {"id": 7})
    monkeypatch.setattr(
        _crud,
        "_broadcast_resource_changed",
        lambda *_a, **_k: events_log.append("broadcast"),
    )

    resp = await _crud._rpc_settings_update_by_id(
        {"values": {"avatar_emoji": "new"}},
        path_params={"name": "AppSettings", "resource_id": "7"},
    )
    assert resp["status"] >= 400
    assert "broadcast" not in events_log
