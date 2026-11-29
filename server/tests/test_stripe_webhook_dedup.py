"""Stripe webhook dedup: dispatch outcome decides replayability.

Covers two regressions in one code path:

* #109 — the dedup marker was committed *before* dispatch, so a failed
  dispatch left the event marked processed and Stripe's retry was
  answered ``already_processed``: a paid subscription silently never
  activated.
* #117 — the check-then-insert was a TOCTOU race, so two concurrent
  duplicate deliveries both passed the SELECT and the loser raised
  ``IntegrityError`` (HTTP 500) instead of being answered
  ``already_processed``.
"""

from __future__ import annotations

import asyncio
import contextlib
import datetime
import os
import threading
import time
from unittest.mock import MagicMock, patch

from sqlalchemy.exc import IntegrityError

from extensions.auth.server import stripe_event_dedup as dedup
from extensions.auth.server.stripe_event import (
    STATUS_FAILED,
    STATUS_PENDING,
    STATUS_PROCESSED,
)

_MODULE = "extensions.auth.server.stripe_event_dedup"


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def _scope_returning(row):
    """Build a fake public_session_scope whose query returns *row*."""
    session = MagicMock()
    chain = session.query.return_value.filter.return_value
    chain.with_for_update.return_value.first.return_value = row
    chain.first.return_value = row
    scope = MagicMock()
    scope.return_value.__enter__.return_value = session
    scope.return_value.__exit__.return_value = False
    return scope, session


def _row(status: str, claimed_at: datetime.datetime | None):
    row = MagicMock()
    row.status = status
    row.claimed_at = claimed_at
    return row


class TestClaimEvent:
    """claim_event decides whether this delivery dispatches."""

    def test_first_delivery_claims_the_event(self) -> None:
        scope, session = _scope_returning(None)
        with patch(f"{_MODULE}.public_session_scope", scope):
            assert dedup.claim_event("evt_new") is True
        session.add.assert_called_once()

    def test_concurrent_duplicate_does_not_dispatch_or_raise(self) -> None:
        """#117: the insert loser is answered, not a 500."""
        scope, session = _scope_returning(None)
        session.add.side_effect = IntegrityError(
            "insert", {}, Exception("duplicate key")
        )
        with patch(f"{_MODULE}.public_session_scope", scope):
            with patch(
                f"{_MODULE}._reclaim_existing", return_value=False
            ) as reclaim:
                assert dedup.claim_event("evt_dup") is False
                reclaim.assert_called_once_with("evt_dup")

    def test_processed_event_is_never_redispatched(self) -> None:
        done = _row(STATUS_PROCESSED, _utcnow())
        scope, _ = _scope_returning(done)
        with patch(f"{_MODULE}.public_session_scope", scope):
            assert dedup._reclaim_existing("evt_done") is False

    def test_failed_dispatch_is_redispatched(self) -> None:
        """#109: a failed dispatch must run again on Stripe's retry."""
        failed = _row(STATUS_FAILED, _utcnow())
        scope, _ = _scope_returning(failed)
        with patch(f"{_MODULE}.public_session_scope", scope):
            assert dedup._reclaim_existing("evt_failed") is True
        assert failed.status == STATUS_PENDING

    def test_fresh_pending_claim_is_left_alone(self) -> None:
        fresh = _row(STATUS_PENDING, _utcnow())
        scope, _ = _scope_returning(fresh)
        with patch(f"{_MODULE}.public_session_scope", scope):
            assert dedup._reclaim_existing("evt_inflight") is False

    def test_abandoned_pending_claim_is_taken_over(self) -> None:
        """A worker that died mid-dispatch must not block recovery."""
        stale_at = _utcnow() - datetime.timedelta(
            seconds=dedup.CLAIM_LEASE_SECONDS + 1
        )
        stale = _row(STATUS_PENDING, stale_at)
        scope, _ = _scope_returning(stale)
        with patch(f"{_MODULE}.public_session_scope", scope):
            assert dedup._reclaim_existing("evt_stale") is True
        assert stale.status == STATUS_PENDING

    def test_naive_claimed_at_is_treated_as_utc(self) -> None:
        """Postgres hands back naive datetimes; staleness still works."""
        naive = _utcnow().replace(tzinfo=None)
        assert dedup._is_stale(naive) is False
        assert dedup._is_stale(None) is True


class TestMarkers:
    """mark_processed / mark_failed move the claim row."""

    def test_mark_processed_sets_status(self) -> None:
        row = _row(STATUS_PENDING, _utcnow())
        scope, _ = _scope_returning(row)
        with patch(f"{_MODULE}.public_session_scope", scope):
            dedup.mark_processed("evt_x")
        assert row.status == STATUS_PROCESSED

    def test_mark_failed_sets_status(self) -> None:
        row = _row(STATUS_PENDING, _utcnow())
        scope, _ = _scope_returning(row)
        with patch(f"{_MODULE}.public_session_scope", scope):
            dedup.mark_failed("evt_x")
        assert row.status == STATUS_FAILED

    def test_missing_row_is_a_noop(self) -> None:
        scope, _ = _scope_returning(None)
        with patch(f"{_MODULE}.public_session_scope", scope):
            dedup.mark_processed("evt_gone")


class TestWebhookRouteOutcome:
    """The route confirms the claim only when dispatch actually returns."""

    _ROUTE = "extensions.auth.server.stripe_routes_webhook"
    _EVENT = {
        "id": "evt_route",
        "type": "checkout.session.completed",
        "data": {"object": {"metadata": {"account_id": "1"}}},
    }

    async def _call(self, dispatch_side_effect):
        from extensions.auth.server import stripe_routes_webhook as route

        req = MagicMock()
        req.headers = {"stripe-signature": "t=1,v1=deadbeef"}

        async def _body() -> bytes:
            return b"{}"

        req.body = _body
        with patch.dict(
            os.environ, {"STRIPE_WEBHOOK_SECRET": "whsec_x"}, clear=True
        ), patch.object(
            route.stripe.Webhook, "construct_event", return_value=self._EVENT
        ), patch.object(
            route, "claim_event", return_value=True
        ), patch.object(
            route, "mark_processed"
        ) as processed, patch.object(
            route, "mark_failed"
        ) as failed, patch.object(
            route, "_dispatch_event", side_effect=dispatch_side_effect
        ):
            try:
                result = await route.stripe_webhook(req)
            except RuntimeError:
                result = "raised"
        return result, processed, failed

    async def test_failed_dispatch_leaves_event_replayable(self) -> None:
        """#109: dispatch raised → mark_failed, and the error propagates.

        Stripe must see a 5xx so it retries; the claim must not be
        confirmed, or the retry would be answered already_processed and
        the paid subscription would never activate.
        """
        result, processed, failed = await self._call(
            RuntimeError("transient DB error")
        )
        assert result == "raised"
        failed.assert_called_once_with("evt_route")
        processed.assert_not_called()

    async def test_successful_dispatch_confirms_the_claim(self) -> None:
        result, processed, failed = await self._call(None)
        assert result == {"status": "ok"}
        processed.assert_called_once_with("evt_route")
        failed.assert_not_called()


class TestConcurrentDelivery:
    """#117: two concurrent deliveries dispatch exactly once.

    Fires two real webhook deliveries with the same event id at the
    same time, against a fake session scope that enforces the unique
    index with commit-time ``IntegrityError``. The insert loser must
    be answered ``already_processed`` without dispatching again, and
    no delivery may raise (a 500 makes Stripe retry the pair).
    """

    _EVENT = {
        "id": "evt_race",
        "type": "checkout.session.completed",
        "data": {"object": {"metadata": {"account_id": "1"}}},
    }

    def _request(self) -> MagicMock:
        req = MagicMock()
        req.headers = {"stripe-signature": "t=1,v1=deadbeef"}

        async def _body() -> bytes:
            return b"{}"

        req.body = _body
        return req

    def test_two_deliveries_dispatch_exactly_once(self) -> None:
        from extensions.auth.server import stripe_routes_webhook as route

        rows: dict = {}
        guard = threading.Lock()

        class _Query:
            def filter(self, *args):
                del args
                return self

            def with_for_update(self):
                return self

            def first(self):
                with guard:
                    return rows.get("evt_race")

        class _Session:
            def __init__(self) -> None:
                self._staged: list = []

            def add(self, row) -> None:
                self._staged.append(row)

            def query(self, model) -> _Query:
                del model
                return _Query()

            def commit(self) -> None:
                with guard:
                    for row in self._staged:
                        known = rows.get(row.stripe_event_id)
                        if known is not None and known is not row:
                            raise IntegrityError(
                                "insert", {}, Exception("dup key")
                            )
                        rows[row.stripe_event_id] = row
                self._staged = []

        @contextlib.contextmanager
        def _scope():
            session = _Session()
            try:
                yield session
                session.commit()
            except Exception:
                session._staged = []
                raise

        dispatches: list = []
        outcomes: list = []
        errors: list = []

        def _spy(event: dict) -> None:
            # Hold the dispatch open so the loser claims mid-flight.
            time.sleep(0.1)
            with guard:
                dispatches.append(event["id"])

        def _deliver() -> None:
            try:
                result = asyncio.run(
                    route.stripe_webhook(self._request())
                )
            except Exception as exc:
                with guard:
                    errors.append(exc)
            else:
                with guard:
                    outcomes.append(result)

        with patch.dict(
            os.environ, {"STRIPE_WEBHOOK_SECRET": "whsec_x"}, clear=True
        ), patch.object(
            route.stripe.Webhook, "construct_event",
            return_value=self._EVENT,
        ), patch.object(
            route, "_dispatch_event", _spy
        ), patch(
            f"{_MODULE}.public_session_scope", _scope
        ):
            threads = [threading.Thread(target=_deliver) for _ in range(2)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=60)

        assert not any(t.is_alive() for t in threads)
        assert errors == []
        assert len(outcomes) == 2
        assert {"status": "ok"} in outcomes
        assert {"status": "already_processed"} in outcomes
        assert dispatches == ["evt_race"]
        assert rows["evt_race"].status == STATUS_PROCESSED


class TestPromoCodeLogging:
    """A promo code is a redeemable entitlement, not log material."""

    def test_failure_log_does_not_contain_the_code(self, caplog) -> None:
        """Triage needs to identify the code, not be able to use it."""
        import logging

        from extensions.auth.server import stripe_routes_webhook as route

        with patch(
            "extensions.auth.server.promo_service.redeem_code",
            side_effect=RuntimeError("db down"),
        ):
            with caplog.at_level(logging.ERROR):
                route._record_promo_redemption("SUMMER50FREE", 42)

        logged = caplog.text
        assert "SUMMER50FREE" not in logged
        assert "sha256:" in logged
        assert "42" in logged

    def test_fingerprint_is_stable_and_short(self) -> None:
        from extensions.auth.server import stripe_routes_webhook as route

        first = route._promo_fingerprint("SUMMER50FREE")
        assert first == route._promo_fingerprint("SUMMER50FREE")
        assert first != route._promo_fingerprint("SUMMER51FREE")
        assert len(first) == len("sha256:") + 12
