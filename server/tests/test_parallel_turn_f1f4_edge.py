"""F4 + edge-case tests for the PARALLEL_TURN toggle (plan §3c).

Shares the recording harness from ``test_parallel_turn_f1f4``:
F4 overlaps RAG prep with doc prep under the tool strategy only,
an identical rewrite is not a firing, and the fast lane wins over
the toggle.
"""

from __future__ import annotations

import threading
import time

import pytest

from test_parallel_turn_f1f4 import (
    FULL_SEQUENCE,
    NON_TRIVIAL,
    FakeManager,
    patch_rewrite,
    run_handle,
)

FAST_SEQUENCE = [
    name for name in FULL_SEQUENCE
    if name not in (
        "_prepare_request_rag",
        "_prepare_request_document_context",
        "_maybe_run_tool_execution_stage",
    )
]
PREP_PAIR = {
    "_prepare_request_rag", "_prepare_request_document_context",
}


def assert_prep_order(records: list[str]) -> None:
    """Assert full order with the prep pair in either position."""
    stable = [r for r in records if r not in PREP_PAIR]
    expect = [r for r in FULL_SEQUENCE if r not in PREP_PAIR]
    assert stable == expect
    assert PREP_PAIR <= set(records)


async def test_toggle_on_identical_rewrite_keeps_speculative(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A rewrite returning the original text is not a firing."""
    monkeypatch.setenv("AIRUNNER_PARALLEL_TURN", "1")
    calls: list[str] = []
    patch_rewrite(monkeypatch, calls, rewritten=NON_TRIVIAL)
    fake = FakeManager(rag_strategy="injection")

    await run_handle(fake, NON_TRIVIAL)

    assert calls == [NON_TRIVIAL]
    assert fake.tooling_calls == [None]


async def test_f4_tool_strategy_overlaps_prep(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Tool strategy: RAG prep and doc prep overlap (F4)."""
    monkeypatch.setenv("AIRUNNER_PARALLEL_TURN", "1")
    await run_handle(FakeManager(), NON_TRIVIAL)  # warm-up
    calls: list[str] = []
    patch_rewrite(monkeypatch, calls)
    fake = FakeManager(prep_delay=0.4)
    start = time.monotonic()
    result = await run_handle(fake, NON_TRIVIAL)
    elapsed = time.monotonic() - start
    assert result == {"response": "ok"}
    assert elapsed < 0.75  # sequential floor is 0.8
    workers = {fake.threads["rag"], fake.threads["doc"]}
    assert threading.get_ident() not in workers
    assert len(workers) == 2
    assert_prep_order(fake.records)


async def test_f4_injection_strategy_stays_sequential(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Injection strategy: prep calls stay sequential on this thread."""
    monkeypatch.setenv("AIRUNNER_PARALLEL_TURN", "1")
    calls: list[str] = []
    patch_rewrite(monkeypatch, calls)
    fake = FakeManager(rag_strategy="injection", prep_delay=0.1)

    await run_handle(fake, NON_TRIVIAL)

    main = threading.get_ident()
    assert fake.threads["rag"] == main
    assert fake.threads["doc"] == main
    assert fake.records == FULL_SEQUENCE


async def test_fast_lane_with_toggle_on_still_skips(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Fast lane wins over the toggle: no fan-out, skips preserved."""
    monkeypatch.setenv("AIRUNNER_PARALLEL_TURN", "1")
    calls: list[str] = []
    patch_rewrite(monkeypatch, calls)
    fake = FakeManager()

    result = await run_handle(fake, "yo")

    assert result == {"response": "ok"}
    assert calls == []
    assert fake.tooling_calls == [None]
    assert fake.records == FAST_SEQUENCE
