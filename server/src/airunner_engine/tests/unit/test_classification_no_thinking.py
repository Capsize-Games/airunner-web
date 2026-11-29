"""Unit tests for thinking-free tool classification.

A thinking model spent its full 2048-token completion budget on
reasoning and returned zero visible text, so classification lost
every category.  Classification answers are a few category words
and must never enable thinking, on any provider.
"""

from __future__ import annotations

import json
import sys
import types
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Optional
from unittest.mock import MagicMock


def _without_reasoning() -> Any:
    """Import the helper under test."""
    from airunner_engine.llm.managers.mixins.tool_classification_mixin.\
        invocation import _without_reasoning

    return _without_reasoning


def test_without_reasoning_returns_model_when_openai_missing() -> None:
    """Without langchain_openai installed, models pass through."""
    assert "langchain_openai" not in sys.modules
    model = SimpleNamespace()
    assert _without_reasoning()(model) is model


def test_without_reasoning_binds_effort_none_for_openai(
    monkeypatch: Any,
) -> None:
    """OpenAI-compat models get reasoning effort none bound."""
    captured: dict[str, Any] = {}

    class FakeChatOpenAI:
        def __init__(self) -> None:
            self.extra_body: dict[str, Any] = {"other": "kept"}

        def bind(self, **kwargs: Any) -> str:
            captured.update(kwargs)
            return "bound-model"

    fake_module = types.ModuleType("langchain_openai")
    fake_module.ChatOpenAI = FakeChatOpenAI  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "langchain_openai", fake_module)

    model = FakeChatOpenAI()
    assert _without_reasoning()(model) == "bound-model"
    assert captured["extra_body"] == {
        "other": "kept",
        "reasoning": {"effort": "none"},
    }


def test_without_reasoning_ignores_other_providers(
    monkeypatch: Any,
) -> None:
    """Non-OpenAI models are returned unchanged."""

    class FakeChatOpenAI:
        pass

    fake_module = types.ModuleType("langchain_openai")
    fake_module.ChatOpenAI = FakeChatOpenAI  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "langchain_openai", fake_module)

    model = SimpleNamespace()
    assert _without_reasoning()(model) is model


class _ClassifyOwner:
    """Minimal owner driving the real classifier mixin."""

    def __init__(self) -> None:
        from airunner_engine.llm.managers.mixins.\
            tool_classification_mixin.classifier import (
                ToolClassificationClassifierMixin,
            )
        from airunner_engine.llm.managers.mixins.\
            tool_classification_mixin.parsing import (
                ToolClassificationParsingMixin,
            )

        class Owner(
            ToolClassificationClassifierMixin,
            ToolClassificationParsingMixin,
        ):
            pass

        self.owner: Any = Owner()
        self.owner.logger = MagicMock()
        self.owner._workflow_manager = SimpleNamespace(
            _original_chat_model=object(),
        )
        self.model = SimpleNamespace(
            enable_thinking=True,
            temperature=0.7,
            tool_choice="auto",
        )
        self.captured: dict[str, Any] = {}
        self.stream_result: tuple[Optional[str], str] = (None, "image")
        self.invoke_result: tuple[Optional[str], str] = (None, "research")
        owner_self = self

        def _get_model() -> Any:
            return owner_self.model

        def _stream(
            chat_model: Any, prompt: str, allow: bool
        ) -> tuple[Optional[str], str]:
            owner_self.captured["thinking"] = chat_model.enable_thinking
            owner_self.captured["prompt"] = prompt
            return owner_self.stream_result

        def _invoke(
            chat_model: Any, prompt: str
        ) -> tuple[Optional[str], str]:
            owner_self.captured["thinking"] = chat_model.enable_thinking
            owner_self.captured["prompt"] = prompt
            return owner_self.invoke_result

        self.owner._get_classification_model = _get_model
        self.owner._stream_classification_response = _stream
        self.owner._invoke_classification_response = _invoke


def _read_record(log_file: Path) -> dict[str, Any]:
    """Return the single JSONL record in *log_file*."""
    with open(log_file, encoding="utf-8") as handle:
        return json.loads(handle.readline())


def test_classify_forces_thinking_off(
    tmp_path: Path, monkeypatch: Any
) -> None:
    """Even with allow_thinking=True the model call has no thinking."""
    log_file = tmp_path / "decisions.jsonl"
    monkeypatch.setenv(
        "AIRUNNER_CLASSIFICATION_DECISION_LOG", str(log_file)
    )
    harness = _ClassifyOwner()

    result = harness.owner._classify_prompt_for_tools(
        "draw a red fox", allow_thinking=True
    )

    assert result == ["image"]
    assert harness.captured["thinking"] is False
    assert harness.captured["prompt"].startswith("/no_think\n")
    assert harness.model.enable_thinking is True  # restored
    record = _read_record(log_file)
    assert record["final_categories"] == ["image"]
    assert record["thinking_chars"] == 0


def test_classify_records_thinking_chars(
    tmp_path: Path, monkeypatch: Any
) -> None:
    """Thinking text length is logged when thinking slips through."""
    log_file = tmp_path / "decisions.jsonl"
    monkeypatch.setenv(
        "AIRUNNER_CLASSIFICATION_DECISION_LOG", str(log_file)
    )
    harness = _ClassifyOwner()
    harness.stream_result = ("hmm, an image request", "image")

    result = harness.owner._classify_prompt_for_tools("draw a fox")

    assert result == ["image"]
    record = _read_record(log_file)
    assert record["thinking_chars"] == len("hmm, an image request")
