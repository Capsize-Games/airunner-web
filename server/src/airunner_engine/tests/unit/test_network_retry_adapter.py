"""Behavioural parity for the network-retry adapter.

Pins the attempt count, the exponential delay sequence, the give-up condition
and the non-transient pass-through of ``call_with_network_retry`` against a
fake sleep, so moving onto ``capsize_commons.http`` is quantified rather than
asserted.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from airunner_engine.utils.network_retry import call_with_network_retry


class _Transient(Exception):
    """Stands in for a transient network error in these tests."""


@pytest.fixture(autouse=True)
def _patch_classifier(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Treat only ``_Transient`` as transient; everything else is fatal."""
    monkeypatch.setattr(
        "airunner_engine.utils.network_retry.is_transient_network_error",
        lambda exc: isinstance(exc, _Transient),
    )
    yield


def test_retries_then_succeeds_with_expected_delay() -> None:
    """One retry: two calls, a single 0.5s sleep, then the result."""
    slept: list[float] = []
    calls = {"n": 0}

    def flaky() -> str:
        calls["n"] += 1
        if calls["n"] == 1:
            raise _Transient("blip")
        return "ok"

    result = call_with_network_retry(
        flaky, max_retries=1, backoff=0.5, sleep=slept.append,
    )
    assert result == "ok"
    assert calls["n"] == 2
    assert slept == [0.5]


def test_delay_sequence_is_exponential_and_uncapped() -> None:
    """``backoff * 2 ** attempt`` per retry, with no jitter and no cap."""
    slept: list[float] = []

    def always_transient() -> None:
        raise _Transient("down")

    with pytest.raises(_Transient, match="down"):
        call_with_network_retry(
            always_transient, max_retries=3, backoff=0.5, sleep=slept.append,
        )
    assert slept == [0.5, 1.0, 2.0]


def test_non_transient_error_is_not_retried() -> None:
    """A non-network error propagates on the first call, unretried."""
    calls = {"n": 0}

    def broken() -> None:
        calls["n"] += 1
        raise ValueError("bug")

    with pytest.raises(ValueError, match="bug"):
        call_with_network_retry(
            broken, max_retries=3, backoff=0.5, sleep=lambda _d: None,
        )
    assert calls["n"] == 1


def test_gives_up_and_reraises_the_original_error() -> None:
    """The original transient error is re-raised once attempts run out."""
    slept: list[float] = []

    def always_transient() -> None:
        raise _Transient("still down")

    with pytest.raises(_Transient, match="still down"):
        call_with_network_retry(
            always_transient, max_retries=1, backoff=0.5, sleep=slept.append,
        )
    assert slept == [0.5]
