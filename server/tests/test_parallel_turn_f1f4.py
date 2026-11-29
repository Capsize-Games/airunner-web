"""F1 fan-out tests for the PARALLEL_TURN toggle (plan §3c).

Toggle off keeps the exact sequential order; toggle on overlaps
rewrite with classify-on-original.
"""

from __future__ import annotations

import logging
import threading
import time
from types import SimpleNamespace
from typing import Any

import pytest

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

# Mirrors test_fast_lane_request.FULL_SEQUENCE (toggle off must match).
FULL_SEQUENCE = [
    "_invalidate_setting_cache", "_apply_request_overrides",
    "_apply_dialogue_conversation_routing", "load", "_ensure_pii_vault",
    "_request_tool_defaults", "_prepare_request_memory",
    "_prepare_request_conversation", "_thread_agent_to_tool_manager",
    "_prepare_request_tooling", "_prepare_request_rag",
    "_prepare_request_document_context",
    "_apply_request_thinking_override",
    "_apply_request_reasoning_effort_override", "_run_preflight",
    "_maybe_run_tool_execution_stage", "_do_generate",
    "_restore_thinking_patches", "_restore_reasoning_effort_patches",
]


class FakeManager:
    """Recording stand-in with delay/thread capture for fan-out."""

    _METHODS = frozenset(FULL_SEQUENCE) | {
        "unload", "_clear_pii_vault", "_do_stateless_generate",
        "_apply_tool_filter", "_set_cheap_stage_hint",
    }

    _RESULTS: dict[str, Any] = {
        "_apply_request_overrides": False,
        "_apply_dialogue_conversation_routing": False,
        "_do_stateless_generate": {"response": "one-shot"},
        "_request_tool_defaults": {},
        "_apply_request_thinking_override": {},
        "_apply_request_reasoning_effort_override": {},
    }

    def __init__(
        self, rag_strategy: str = "tool",
        tooling_delay: float = 0.0, prep_delay: float = 0.0,
    ) -> None:
        """Set neutral defaults, delays, and empty call records."""
        self.records: list[str] = []
        self.tooling_calls: list[Any] = []
        self.threads: dict[str, int] = {}
        self.generate_kwargs: dict[str, Any] = {}
        self.tooling_results: dict[Any, Any] = {}
        self.rag_strategy = rag_strategy
        self.tooling_delay = tooling_delay
        self.prep_delay = prep_delay
        self.logger = logging.getLogger("test_parallel_turn_f1f4")
        self._current_request_id: Any = None
        self._chat_model: Any = None
        self._workflow_manager: Any = None
        self._tool_manager: Any = None
        self.llm_generator_settings: Any = None
        self.llm_settings: Any = None

    def __getattr__(self, name: str) -> Any:
        """Serve recording stubs for known manager methods only."""
        if name not in self._METHODS:
            raise AttributeError(name)

        def run(*args: Any, **kwargs: Any) -> Any:
            self.records.append(name)
            return self._RESULTS.get(name)
        return run

    def _rag_strategy(self) -> str:
        """Return the configured RAG strategy for this fake."""
        return self.rag_strategy

    def _prepare_request_tooling(
        self,
        data: dict,
        llm_request: Any,
        prompt_override: str | None = None,
    ) -> tuple[bool, list[str], Any]:
        """Record the override, delay, and return the canned plan."""
        time.sleep(self.tooling_delay)
        self.records.append("_prepare_request_tooling")
        self.threads["tooling"] = threading.get_ident()
        self.tooling_calls.append(prompt_override)
        result = self.tooling_results.get(
            prompt_override, (True, [], None)
        )
        if llm_request is not None:
            llm_request.tool_categories = list(result[1])
        return result

    def _prepare_request_rag(
        self, data: dict, llm_request: Any, selected: list[str]
    ) -> None:
        """Record RAG prep with delay and thread capture."""
        time.sleep(self.prep_delay)
        self.records.append("_prepare_request_rag")
        self.threads["rag"] = threading.get_ident()

    def _prepare_request_document_context(
        self, data: dict, llm_request: Any
    ) -> None:
        """Record doc prep with delay and thread capture."""
        time.sleep(self.prep_delay)
        self.records.append("_prepare_request_document_context")
        self.threads["doc"] = threading.get_ident()

    async def _do_generate(self, *args: Any, **kwargs: Any) -> Any:
        """Record generation kwargs and return a canned reply."""
        self.records.append("_do_generate")
        self.generate_kwargs = dict(kwargs)
        return {"response": "ok"}


def make_data(prompt: str) -> dict:
    """Return minimal request data carrying *prompt*."""
    return {
        "request_id": "req-1",
        "conversation_id": 7,
        "request_data": {
            "prompt": prompt,
            "action": "chat",
            "llm_request": SimpleNamespace(stateless=False),
        },
    }


def patch_rewrite(
    monkeypatch: pytest.MonkeyPatch,
    calls: list[str],
    rewritten: str | None = None,
    delay: float = 0.0,
) -> dict[str, int]:
    """Patch the rewrite helper; return its thread capture."""
    found: dict[str, int] = {}

    def fake_rewrite(owner: Any, data: dict) -> str | None:
        time.sleep(delay)
        calls.append(data["request_data"]["prompt"])
        found["rewrite"] = threading.get_ident()
        return rewritten

    monkeypatch.setattr(f"{MAIN}._maybe_rewrite_data_prompt", fake_rewrite)
    return found


async def run_handle(fake: FakeManager, prompt: str) -> dict:
    """Run the real handle_request against the fake manager."""
    return await RequestHandlingCoreMixin.handle_request(
        fake, make_data(prompt)
    )


async def test_toggle_off_runs_sequential_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Toggle off: today's exact order, all on the calling thread."""
    monkeypatch.setenv("AIRUNNER_PARALLEL_TURN", "0")
    calls: list[str] = []
    threads = patch_rewrite(monkeypatch, calls)
    fake = FakeManager()

    result = await run_handle(fake, NON_TRIVIAL)

    assert result == {"response": "ok"}
    assert calls == [NON_TRIVIAL]
    assert fake.tooling_calls == [None]
    assert fake.records == FULL_SEQUENCE
    main = threading.get_ident()
    assert threads["rewrite"] == main
    assert set(fake.threads.values()) == {main}


async def test_toggle_on_overlaps_rewrite_and_classify(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Toggle on: rewrite and classify-on-original overlap (F1)."""
    monkeypatch.setenv("AIRUNNER_PARALLEL_TURN", "1")
    await run_handle(FakeManager(), NON_TRIVIAL)  # warm-up
    calls: list[str] = []
    threads = patch_rewrite(monkeypatch, calls, delay=0.4)
    fake = FakeManager(tooling_delay=0.4, rag_strategy="injection")
    start = time.monotonic()
    result = await run_handle(fake, NON_TRIVIAL)
    elapsed = time.monotonic() - start
    assert result == {"response": "ok"}
    assert elapsed < 0.75  # sequential floor is 0.8
    assert calls == [NON_TRIVIAL]
    assert fake.tooling_calls == [None]
    assert fake.records == FULL_SEQUENCE
    workers = {threads["rewrite"], fake.threads["tooling"]}
    assert threading.get_ident() not in workers
    assert len(workers) == 2


async def test_toggle_on_rewrite_fires_reclassifies(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A fired rewrite discards the speculative plan; rewritten wins."""
    monkeypatch.setenv("AIRUNNER_PARALLEL_TURN", "1")
    rewritten = "scoped rewrite about galaxy formation"
    calls: list[str] = []
    patch_rewrite(monkeypatch, calls, rewritten=rewritten)
    fake = FakeManager(rag_strategy="injection")
    fake.tooling_results = {
        None: (False, ["orig"], None), rewritten: (True, ["re"], "sys"),
    }
    data = make_data(NON_TRIVIAL)
    result = await RequestHandlingCoreMixin.handle_request(fake, data)
    assert result == {"response": "ok"}
    assert calls == [NON_TRIVIAL]
    assert fake.tooling_calls == [None, rewritten]
    got = data["request_data"]["llm_request"].tool_categories
    assert got == ["re"]
    assert fake.generate_kwargs["skip_tool_setup"] is True
