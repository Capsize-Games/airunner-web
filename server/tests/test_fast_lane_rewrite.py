"""Unit tests for the rewrite heuristic gate (slice 2).

Stubs ``run_prompt_rewrite_stage`` and counts invocations: no
rewrite call for trivial or low-score turns, exactly one call
otherwise, with the reason logged in each case.
"""

from __future__ import annotations

import logging
import sys
from types import ModuleType, SimpleNamespace
from typing import Any, Optional

import pytest

from airunner_engine.llm.fast_lane import (
    matches_simple_detector,
    prompt_complexity,
)
from airunner_engine.llm.managers.mixins.request_handling_mixin._rewrite \
    import _maybe_rewrite_data_prompt

PROJECT = "fast_lane_rewrite_test"
MODULE_NAME = (
    f"projects.{PROJECT}.server.prompt_rewrite_stage"
)

# Score ~0.29 with no detector match (over the 120-char no-tool
# cap): a turn where the rewrite must still run.
HIGH_SCORE_PROMPT = (
    "tell me a joke about entropy, quantum thermodynamics, "
    "and electromagnetic relativity because physics, however, "
    "is hilarious"
)


def _owner() -> Any:
    """Return an owner stub with a rewrite model configured."""
    return SimpleNamespace(
        _specialized_chat_models={"PROMPT_REWRITE": object()},
        logger=logging.getLogger("test_fast_lane_rewrite"),
    )


def _install_stage(
    monkeypatch: pytest.MonkeyPatch,
    calls: list[str],
    rewritten: Optional[str] = None,
    reason: str = "scope acceptable",
) -> None:
    """Install a stub rewrite stage counting its invocations."""
    def run_stage(chat_model: Any, prompt: str) -> tuple[Any, str]:
        calls.append(prompt)
        return rewritten, reason

    module = ModuleType(MODULE_NAME)
    setattr(module, "run_prompt_rewrite_stage", run_stage)
    monkeypatch.setitem(sys.modules, MODULE_NAME, module)
    monkeypatch.setenv("AIRUNNER_PROJECT", PROJECT)


def _data(prompt: str) -> dict:
    """Return minimal request data carrying *prompt*."""
    return {"request_data": {"prompt": prompt}}


def _watch(owner: Any, caplog: pytest.LogCaptureFixture) -> None:
    """Attach caplog's handler directly to the owner logger.

    First DB access in a process reconfigures root logging,
    which silently detaches pure caplog capture; a direct
    handler is immune to that.
    """
    owner.logger.addHandler(caplog.handler)
    owner.logger.setLevel(logging.DEBUG)


def test_trivial_turn_skips_rewrite(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A trivial greeting makes zero rewrite calls."""
    calls: list[str] = []
    _install_stage(monkeypatch, calls)
    assert matches_simple_detector("yo")
    owner = _owner()
    _watch(owner, caplog)

    result = _maybe_rewrite_data_prompt(owner, _data("yo"))

    assert result is None
    assert calls == []
    assert "skipped (trivial" in caplog.text


def test_low_score_turn_skips_rewrite(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A low-score non-detector turn makes zero rewrite calls."""
    calls: list[str] = []
    _install_stage(monkeypatch, calls)
    assert not matches_simple_detector("ok")
    assert prompt_complexity("ok") < 0.25
    owner = _owner()
    _watch(owner, caplog)

    result = _maybe_rewrite_data_prompt(owner, _data("ok"))

    assert result is None
    assert calls == []
    assert "skipped (0." in caplog.text


def test_high_score_turn_runs_rewrite(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A high-score turn runs the rewrite exactly once."""
    calls: list[str] = []
    _install_stage(monkeypatch, calls, "scoped rewrite",
                   "scoped down")
    assert not matches_simple_detector(HIGH_SCORE_PROMPT)
    assert prompt_complexity(HIGH_SCORE_PROMPT) >= 0.25
    owner = _owner()
    _watch(owner, caplog)

    result = _maybe_rewrite_data_prompt(owner, _data(HIGH_SCORE_PROMPT))

    assert result == "scoped rewrite"
    assert calls == [HIGH_SCORE_PROMPT]
    assert "running (" in caplog.text


def test_no_rewrite_model_still_short_circuits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without a PROMPT_REWRITE model nothing runs (unchanged)."""
    calls: list[str] = []
    _install_stage(monkeypatch, calls)
    owner = _owner()
    owner._specialized_chat_models = {}

    result = _maybe_rewrite_data_prompt(
        owner, _data(HIGH_SCORE_PROMPT)
    )

    assert result is None
    assert calls == []


def test_stage_failure_passes_original_through(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failing stage returns None (existing passthrough)."""
    def run_stage(chat_model: Any, prompt: str) -> tuple[Any, str]:
        raise RuntimeError("model down")

    module = ModuleType(MODULE_NAME)
    setattr(module, "run_prompt_rewrite_stage", run_stage)
    monkeypatch.setitem(sys.modules, MODULE_NAME, module)
    monkeypatch.setenv("AIRUNNER_PROJECT", PROJECT)

    result = _maybe_rewrite_data_prompt(
        _owner(), _data(HIGH_SCORE_PROMPT)
    )

    assert result is None
