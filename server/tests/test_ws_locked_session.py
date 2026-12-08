"""Tests for the locked-session DEK flow in ``unified_events``.

When the in-memory DEK cache has no entry for the connecting account
(server restart / TTL expiry), the socket must enter a *locked* state
(``encryption_unlock_required`` + close 4403) so the client can show
an unlock prompt and resume — never a silent ``force_logout`` to
``/login``. Truly revoked sessions
(``session_expired_or_revoked``) must still force-logout.
"""
from __future__ import annotations

import inspect


def _source() -> str:
    from airunner_engine.api.routes import events

    return inspect.getsource(events.unified_events)


def _stale_block() -> str:
    """Return only the stale-encryption-session detection block.

    Scoping matters: the A3 first-frame branches elsewhere in the
    same function already emit ``encryption_unlock_required`` — the
    defect is specifically the stale-cache branch below them.
    """
    source = _source()
    start = source.find("Stale encryption session detection")
    assert start != -1, "stale-session detection block missing"
    end = source.find("Push bootstrap data", start)
    assert end != -1, "bootstrap section missing after stale block"
    return source[start:end]


class TestUnlockRequiredOnStaleDek:
    """The stale-DEK branch locks instead of logging out."""

    def test_sends_encryption_unlock_required(self) -> None:
        """The stale branch emits ``encryption_unlock_required``."""
        assert '"type": "encryption_unlock_required"' in _stale_block()

    def test_stale_branch_closes_with_4403(self) -> None:
        """The locked socket closes with the A3 unlock code."""
        assert "close(code=4403)" in _stale_block()

    def test_stale_branch_sends_no_force_logout(self) -> None:
        """No ``force_logout`` frame is tied to the stale DEK
        reason — that silent logout is the defect under test."""
        block = _stale_block()
        assert '"type": "force_logout"' not in block
        assert '"reason": "encryption_session_expired"' not in block

    def test_bootstrap_still_gated_when_locked(self) -> None:
        """The bootstrap push stays skipped while locked so no
        undecryptable payload reaches the client pre-unlock."""
        assert "if not stale_session:" in _source()

    def test_stale_check_still_uses_dek_cache(self) -> None:
        """The staleness probe still reads the in-memory DEK cache
        and only applies to password-envelope accounts."""
        block = _stale_block()
        assert "cache_get" in block
        assert "_account_has_dek_envelope" in block


class TestForceLogoutKeptForRevokedSessions:
    """Revoked/expired sessions must still force-logout."""

    def test_revoked_branch_sends_force_logout(self) -> None:
        """``session_expired_or_revoked`` keeps its ``force_logout``
        frame and 4401 close."""
        source = _source()
        assert '"type": "force_logout"' in source
        assert '"reason": "session_expired_or_revoked"' in source
        assert "close(code=4401)" in source


class _FakeWebSocket:
    """Minimal WebSocket stub recording sent frames and close calls."""

    def __init__(self, incoming: list[dict] | None = None) -> None:
        self.sent_text: list[str] = []
        self.close_codes: list[int | None] = []
        self.state = type("State", (), {"dek_unlocked": True})()
        self._incoming = list(incoming or [])
        self.close_error: Exception | None = None

    async def accept(self, **_kw) -> None:
        return None

    async def send_text(self, text: str) -> None:
        self.sent_text.append(text)

    async def receive_json(self) -> dict:
        if self._incoming:
            return self._incoming.pop(0)
        raise RuntimeError("eof")

    async def close(self, code: int = 1000, **_kw) -> None:
        self.close_codes.append(code)
        if self.close_error is not None:
            raise self.close_error


def _patch_ws_deps(monkeypatch, *, revoked: bool = False) -> None:
    """Stub WS auth/tenant helpers for isolated unified_events tests."""
    from contextlib import contextmanager
    from airunner_engine.api import ws_tenant

    async def _resolve(_ws):
        return "tenant_test", 42, True

    @contextmanager
    def _scope(_ws):
        yield "tenant_test", 42

    monkeypatch.setattr(
        ws_tenant, "resolve_ws_tenant_or_first_frame", _resolve
    )
    monkeypatch.setattr(ws_tenant, "ws_tenant_scope", _scope)
    monkeypatch.setattr(ws_tenant, "ws_selected_subprotocol", lambda _w: None)
    monkeypatch.setattr(
        ws_tenant, "verify_ws_session_active", lambda _w: not revoked
    )


class TestSingleCloseBehavior:
    """Verify stale DEK and revoked sessions each close once."""

    async def test_stale_dek_single_4403_close(self, monkeypatch) -> None:
        """Stale DEK sends unlock_required and closes ONCE with 4403."""
        import json
        from airunner_engine.api.routes import events
        from airunner_engine.utils.crypto import dek_cache

        _patch_ws_deps(monkeypatch)
        monkeypatch.setattr(
            events, "_account_has_dek_envelope", lambda _aid: True
        )
        monkeypatch.setattr(dek_cache, "cache_get", lambda _aid: None)
        ws = _FakeWebSocket()
        await events.unified_events(ws)
        frames = [json.loads(item) for item in ws.sent_text]
        assert frames == [{"type": "encryption_unlock_required"}]
        assert ws.close_codes == [4403]

    async def test_stale_dek_tolerates_close_error(self, monkeypatch) -> None:
        """Client disconnect before 4403 close does not crash."""
        from airunner_engine.api.routes import events
        from airunner_engine.utils.crypto import dek_cache

        _patch_ws_deps(monkeypatch)
        monkeypatch.setattr(
            events, "_account_has_dek_envelope", lambda _aid: True
        )
        monkeypatch.setattr(dek_cache, "cache_get", lambda _aid: None)
        ws = _FakeWebSocket()
        ws.close_error = RuntimeError("already closed")
        await events.unified_events(ws)
        assert ws.close_codes == [4403]

    async def test_revoked_session_single_4401_close(
        self, monkeypatch
    ) -> None:
        """Revoked session emits force_logout and closes ONCE with 4401."""
        import json
        from airunner_engine.api.routes import events, events_bootstrap

        _patch_ws_deps(monkeypatch, revoked=True)
        monkeypatch.setattr(
            events, "_account_has_dek_envelope", lambda _aid: False
        )

        async def _boot(_aid, _ws):
            return {"ok": True}

        monkeypatch.setattr(events_bootstrap, "build_bootstrap_payload", _boot)
        ws = _FakeWebSocket(incoming=[{"type": "ping"}])
        await events.unified_events(ws)
        frames = [json.loads(item) for item in ws.sent_text]
        assert frames[-1] == {
            "type": "force_logout",
            "reason": "session_expired_or_revoked",
        }
        assert ws.close_codes == [4401]
