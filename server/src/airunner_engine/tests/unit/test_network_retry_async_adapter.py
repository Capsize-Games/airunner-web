"""Behavioural parity for the async network-retry adapter.

Mirrors ``test_network_retry_adapter.py``: pins the attempt count, the
exponential delay sequence, the give-up condition and the
non-transient pass-through of ``call_with_network_retry_async``
against a fake async sleep, so the async twin is quantified rather
than asserted.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from airunner_engine.utils.network_retry import (
    call_with_network_retry_async,
)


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


async def _record(slept: list[float], delay: float) -> None:
    """Fake async sleep that records the requested delay."""
    slept.append(delay)


async def test_retries_then_succeeds_with_expected_delay() -> None:
    """One retry: two calls, a single 0.5s sleep, then the result."""
    slept: list[float] = []
    calls = {"n": 0}

    async def flaky() -> str:
        calls["n"] += 1
        if calls["n"] == 1:
            raise _Transient("blip")
        return "ok"

    async def sleep(delay: float) -> None:
        await _record(slept, delay)

    result = await call_with_network_retry_async(
        flaky, max_retries=1, backoff=0.5, sleep=sleep,
    )
    assert result == "ok"
    assert calls["n"] == 2
    assert slept == [0.5]


async def test_delay_sequence_is_exponential_and_uncapped() -> None:
    """``backoff * 2 ** attempt`` per retry, with no jitter and no cap."""
    slept: list[float] = []

    async def always_transient() -> None:
        raise _Transient("down")

    async def sleep(delay: float) -> None:
        await _record(slept, delay)

    with pytest.raises(_Transient, match="down"):
        await call_with_network_retry_async(
            always_transient, max_retries=3, backoff=0.5, sleep=sleep,
        )
    assert slept == [0.5, 1.0, 2.0]


async def test_non_transient_error_is_not_retried() -> None:
    """A non-network error propagates on the first call, unretried."""
    calls = {"n": 0}

    async def broken() -> None:
        calls["n"] += 1
        raise ValueError("bug")

    async def sleep(delay: float) -> None:
        await _record([], delay)

    with pytest.raises(ValueError, match="bug"):
        await call_with_network_retry_async(
            broken, max_retries=3, backoff=0.5, sleep=sleep,
        )
    assert calls["n"] == 1


async def test_gives_up_and_reraises_the_original_error() -> None:
    """The original transient error is re-raised once attempts run out."""
    slept: list[float] = []

    async def always_transient() -> None:
        raise _Transient("still down")

    async def sleep(delay: float) -> None:
        await _record(slept, delay)

    with pytest.raises(_Transient, match="still down"):
        await call_with_network_retry_async(
            always_transient, max_retries=1, backoff=0.5, sleep=sleep,
        )
    assert slept == [0.5]
