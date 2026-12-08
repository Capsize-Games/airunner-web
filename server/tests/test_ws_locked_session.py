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
