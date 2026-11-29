"""Unit tests for the PARALLEL_TURN feature flag.

The flag defaults off (parallel fan-out burns more tokens); an
explicit env override or pipeline key enables it.
"""

from __future__ import annotations

import pytest

from airunner_engine.llm.parallel_turn import (
    is_parallel_turn_enabled,
)


def test_pipeline_default_is_off() -> None:
    """The shipped default must be disabled."""
    from airunner_engine.llm.pipeline_defaults import (
        PIPELINE_DEFAULTS,
    )

    assert PIPELINE_DEFAULTS["PARALLEL_TURN"]["enabled"] is False


def test_env_on_enables(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An explicit env opt-in enables the flag."""
    monkeypatch.setenv("AIRUNNER_PARALLEL_TURN", "1")
    assert is_parallel_turn_enabled() is True


def test_env_off_disables(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An explicit env opt-out disables the flag."""
    monkeypatch.setenv("AIRUNNER_PARALLEL_TURN", "0")
    assert is_parallel_turn_enabled() is False


def test_pipeline_key_enables(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without env, the pipeline key decides."""
    monkeypatch.delenv("AIRUNNER_PARALLEL_TURN", raising=False)
    monkeypatch.setattr(
        "airunner_engine.llm.pipeline_loader.pipeline_config",
        lambda key: {"enabled": True},
    )
    assert is_parallel_turn_enabled() is True


def test_unreadable_config_disables(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Config failure fails closed (sequential path)."""
    monkeypatch.delenv("AIRUNNER_PARALLEL_TURN", raising=False)

    def _boom(key: str) -> dict:
        raise RuntimeError("no config")

    monkeypatch.setattr(
        "airunner_engine.llm.pipeline_loader.pipeline_config",
        _boom,
    )
    assert is_parallel_turn_enabled() is False
