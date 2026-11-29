"""Turn-level tests for the fast-lane gate in handle_request.

Drives the real ``RequestHandlingCoreMixin.handle_request`` with a
recording fake manager: trivial turns must skip rewrite, RAG/doc
prep, and the cheap stage while keeping tooling, preflight, and
generation; non-trivial turns must run every stage in order.
"""

from __future__ import annotations

import logging
from types import SimpleNamespace
from typing import Any

import pytest

from airunner_engine.llm.fast_lane import is_fast_lane
from airunner_engine.llm.managers.mixins.request_handling_mixin._main import (
    RequestHandlingCoreMixin,
)

MAIN = (
    "airunner_engine.llm.managers.mixins.request_handling_mixin._main"
)
NON_TRIVIAL = (
    "search for the latest news about artificial intelligence "
    "research"
)

# Exact per-lane stage sequences (rewrite is module-level and
# recorded separately).  Pins full-lane behavior byte-identically.
FULL_SEQUENCE = [
    "_invalidate_setting_cache", "_apply_request_overrides",
    "_apply_dialogue_conversation_routing", "load",
    "_ensure_pii_vault", "_request_tool_defaults",
    "_prepare_request_memory", "_prepare_request_conversation",
    "_thread_agent_to_tool_manager", "_prepare_request_tooling",
    "_prepare_request_rag", "_prepare_request_document_context",
    "_apply_request_thinking_override",
    "_apply_request_reasoning_effort_override",
    "_run_preflight", "_maybe_run_tool_execution_stage",
    "_do_generate", "_restore_thinking_patches",
    "_restore_reasoning_effort_patches",
]
FAST_SEQUENCE = [
    name for name in FULL_SEQUENCE
    if name not in (
        "_prepare_request_rag",
        "_prepare_request_document_context",
        "_maybe_run_tool_execution_stage",
    )
]


class FakeManager:
    """Recording duck-typed stand-in for the LLM manager."""

    _METHODS = frozenset({
        "_invalidate_setting_cache", "_apply_request_overrides",
        "unload", "_apply_dialogue_conversation_routing", "load",
        "_ensure_pii_vault", "_clear_pii_vault",
        "_do_stateless_generate", "_request_tool_defaults",
        "_prepare_request_memory", "_prepare_request_conversation",
        "_thread_agent_to_tool_manager", "_prepare_request_tooling",
        "_prepare_request_rag", "_prepare_request_document_context",
        "_apply_request_thinking_override",
        "_apply_request_reasoning_effort_override",
        "_run_preflight", "_maybe_run_tool_execution_stage",
        "_apply_tool_filter", "_set_cheap_stage_hint",
        "_do_generate", "_restore_thinking_patches",
        "_restore_reasoning_effort_patches",
    })

    _RESULTS: dict[str, Any] = {
        "_apply_request_overrides": False,
        "_apply_dialogue_conversation_routing": False,
        "_do_stateless_generate": {"response": "one-shot"},
        "_request_tool_defaults": {},
        "_prepare_request_tooling": (True, [], None),
        "_apply_request_thinking_override": {},
        "_apply_request_reasoning_effort_override": {},
        "_do_generate": {"response": "ok"},
    }

    def __init__(self) -> None:
        """Set neutral defaults and an empty call record."""
        self.records: list[str] = []
        self.logger = logging.getLogger("test_fast_lane_request")
        self._current_request_id: Any = None
        self._interrupted = False
        self._chat_model: Any = None
        self._workflow_manager: Any = None
        self._tool_manager: Any = None
        self._active_rag_context: Any = "STALE"
        self.llm_request: Any = None
        self.llm_generator_settings: Any = None
        self.llm_settings: Any = None

    def __getattr__(self, name: str) -> Any:
        """Serve recording stubs for known manager methods only."""
        if name not in self._METHODS:
            raise AttributeError(name)
        if name == "_do_generate":
            async def run_async(*args: Any, **kwargs: Any) -> Any:
                self.records.append(name)
                return self._RESULTS[name]
            return run_async

        def run(*args: Any, **kwargs: Any) -> Any:
            self.records.append(name)
            return self._RESULTS.get(name)
        return run


def _data(prompt: str, stateless: bool = False) -> dict:
    """Return minimal request data carrying *prompt*."""
    return {
        "request_id": "req-1",
        "conversation_id": 7,
        "request_data": {
            "prompt": prompt,
            "action": "chat",
            "llm_request": SimpleNamespace(stateless=stateless),
        },
    }


def _patch_rewrite(
    monkeypatch: pytest.MonkeyPatch, calls: list[str]
) -> None:
    """Replace the module rewrite helper with a recorder."""
    def fake_rewrite(owner: Any, data: dict) -> None:
        calls.append(data["request_data"]["prompt"])
        return None

    monkeypatch.setattr(
        f"{MAIN}._maybe_rewrite_data_prompt", fake_rewrite
    )


async def _handle(fake: FakeManager, prompt: str) -> dict:
    """Run the real handle_request against the fake manager."""
    return await RequestHandlingCoreMixin.handle_request(
        fake, _data(prompt)
    )


def _watch(fake: FakeManager, caplog: pytest.LogCaptureFixture) -> None:
    """Attach caplog's handler directly to the fake logger.

    First DB access in a process reconfigures root logging,
    which silently detaches pure caplog capture; a direct
    handler is immune to that.
    """
    fake.logger.addHandler(caplog.handler)
    fake.logger.setLevel(logging.DEBUG)


async def test_trivial_turn_skips_stages(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A trivial turn skips rewrite/RAG/cheap but still generates."""
    calls: list[str] = []
    _patch_rewrite(monkeypatch, calls)
    fake = FakeManager()
    _watch(fake, caplog)

    result = await _handle(fake, "yo")

    assert result == {"response": "ok"}
    assert calls == []
    assert fake.records == FAST_SEQUENCE
    assert "[FAST LANE]" in caplog.text
    assert is_fast_lane(fake)
    # Stale RAG context from a prior turn must not leak through.
    assert fake._active_rag_context is None


async def test_non_trivial_turn_runs_full_lane(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A lookup turn runs every stage, in the original order."""
    calls: list[str] = []
    _patch_rewrite(monkeypatch, calls)
    fake = FakeManager()
    _watch(fake, caplog)

    result = await _handle(fake, NON_TRIVIAL)

    assert result == {"response": "ok"}
    assert calls == [NON_TRIVIAL]
    assert fake.records == FULL_SEQUENCE
    assert "[FAST LANE]" not in caplog.text
    assert not is_fast_lane(fake)


async def test_retry_after_lookup_runs_full_lane(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A greeting after a lookup is not a trivial turn."""
    calls: list[str] = []
    _patch_rewrite(monkeypatch, calls)
    history = SimpleNamespace(
        recent_tool_names=lambda window=10: ["search_news"]
    )
    memory = SimpleNamespace(message_history=history)
    fake = FakeManager()
    fake._workflow_manager = SimpleNamespace(_memory=memory)

    await _handle(fake, "yo")

    assert calls == ["yo"]
    assert fake.records == FULL_SEQUENCE
    assert not is_fast_lane(fake)


async def test_stateless_bypasses_gate(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Stateless one-shots return before the gate runs."""
    calls: list[str] = []
    _patch_rewrite(monkeypatch, calls)
    fake = FakeManager()
    _watch(fake, caplog)

    result = await RequestHandlingCoreMixin.handle_request(
        fake, _data("yo", stateless=True)
    )

    assert result == {"response": "one-shot"}
    assert calls == []
    assert "[FAST LANE]" not in caplog.text
    assert not hasattr(fake, "_fast_lane_trivial")
