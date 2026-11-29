"""Tests for extension-contributed per-turn context and pipeline
metadata.

Covers the phase-1 dependency inversion in plans/repo-separation.md
(issue #249): the engine must get its product-specific per-turn
context, pipeline display metadata and tool-only fallback text from
extensions rather than importing product modules by literal path.
"""

from __future__ import annotations

import pytest

from airunner_engine.extensions import pipeline_contributions
from airunner_engine.extensions.config import ExtensionConfig
from airunner_engine.extensions import loader as loader_module


class _Sample(ExtensionConfig):
    """A stand-in extension contributing pipeline config."""

    name = "sample"

    def newspaper_snapshot(self):
        return "[World today]\nsample headline"

    def productivity_snapshot(self, user_id, chatbot_id, omnipotent):
        return {"tasks": [f"task for {user_id}"]}

    def personal_knowledge_context(
        self, query, user_id, chatbot_id, omnipotent
    ):
        if not omnipotent:
            return None
        return f"personal context for {query}"

    def dialogue_prompt_source(self) -> str:
        return "sample/prompt.py"

    def tool_only_fallback_message(self, effective_tools):
        if "execute_command" in effective_tools:
            return "sample ran a command"
        return None

    def embedding_provider(self):
        return "sample-provider"

    def system_prompt_canaries(self):
        return ["sample canary phrase"]


class _Other(ExtensionConfig):
    """A second extension contributing a different snapshot key."""

    name = "other"

    def productivity_snapshot(self, user_id, chatbot_id, omnipotent):
        return {"goals": ["sample goal"]}


class _Broken(ExtensionConfig):
    """An extension whose hooks raise."""

    name = "broken"

    def newspaper_snapshot(self):
        raise RuntimeError("boom")

    def productivity_snapshot(self, user_id, chatbot_id, omnipotent):
        raise RuntimeError("boom")

    def dialogue_prompt_source(self):
        raise RuntimeError("boom")

    def tool_only_fallback_message(self, effective_tools):
        raise RuntimeError("boom")

    def embedding_provider(self):
        raise RuntimeError("boom")

    def system_prompt_canaries(self):
        raise RuntimeError("boom")


@pytest.fixture
def loaded(monkeypatch):
    """Install given configs as the loaded extension set."""

    def _install(*configs: ExtensionConfig) -> None:
        loader = loader_module.ExtensionLoader()
        loader.configs = {c.name: c for c in configs}
        monkeypatch.setattr(loader, "load", lambda: loader.configs)
        monkeypatch.setattr(
            pipeline_contributions, "get_loader", lambda: loader
        )

    return _install


def test_newspaper_snapshot_returns_first_hit(loaded):
    loaded(_Sample())
    assert (
        pipeline_contributions.newspaper_snapshot()
        == "[World today]\nsample headline"
    )


def test_newspaper_snapshot_survives_a_broken_extension(loaded, caplog):
    loaded(_Broken(), _Sample())
    with caplog.at_level("ERROR"):
        result = pipeline_contributions.newspaper_snapshot()
    assert result == "[World today]\nsample headline"
    assert "broken" in caplog.text


def test_productivity_snapshot_merges_across_extensions(loaded):
    loaded(_Sample(), _Other())
    snapshot = pipeline_contributions.productivity_snapshot(1, None, False)
    assert snapshot == {
        "tasks": ["task for 1"],
        "goals": ["sample goal"],
    }


def test_productivity_snapshot_survives_a_broken_extension(
    loaded, caplog
):
    loaded(_Broken(), _Sample())
    with caplog.at_level("ERROR"):
        snapshot = pipeline_contributions.productivity_snapshot(
            1, None, False
        )
    assert snapshot == {"tasks": ["task for 1"]}
    assert "broken" in caplog.text


def test_personal_knowledge_context_is_gated_and_extension_owned(loaded):
    loaded(_Sample())
    assert pipeline_contributions.personal_knowledge_context(
        "local tools", 1, 2, False
    ) is None
    assert pipeline_contributions.personal_knowledge_context(
        "local tools", 1, 2, True
    ) == "personal context for local tools"


def test_dialogue_prompt_source_returns_first_hit(loaded):
    loaded(_Sample())
    assert (
        pipeline_contributions.dialogue_prompt_source() == "sample/prompt.py"
    )


def test_tool_only_fallback_message_defers_when_none_matches(loaded):
    loaded(_Sample())
    assert (
        pipeline_contributions.tool_only_fallback_message(["read_file"])
        is None
    )


def test_tool_only_fallback_message_returns_a_match(loaded):
    loaded(_Sample())
    assert (
        pipeline_contributions.tool_only_fallback_message(
            ["execute_command"]
        )
        == "sample ran a command"
    )


def test_embedding_provider_returns_first_hit(loaded):
    loaded(_Sample())
    assert pipeline_contributions.embedding_provider() == "sample-provider"


def test_embedding_provider_survives_a_broken_extension(loaded, caplog):
    loaded(_Broken(), _Sample())
    with caplog.at_level("ERROR"):
        result = pipeline_contributions.embedding_provider()
    assert result == "sample-provider"
    assert "broken" in caplog.text


def test_system_prompt_canaries_merges_across_extensions(loaded):
    class _Other(_Sample):
        name = "other"

        def system_prompt_canaries(self):
            return ["other canary phrase"]

    loaded(_Sample(), _Other())
    assert pipeline_contributions.system_prompt_canaries() == [
        "sample canary phrase", "other canary phrase",
    ]


def test_system_prompt_canaries_survives_a_broken_extension(
    loaded, caplog
):
    loaded(_Broken(), _Sample())
    with caplog.at_level("ERROR"):
        result = pipeline_contributions.system_prompt_canaries()
    assert result == ["sample canary phrase"]
    assert "broken" in caplog.text


def test_no_extensions_yields_empty_contributions(loaded):
    loaded()
    assert pipeline_contributions.newspaper_snapshot() is None
    assert pipeline_contributions.productivity_snapshot(1, None, False) == {}
    assert pipeline_contributions.personal_knowledge_context(
        "local tools", 1, None, True
    ) is None
    assert pipeline_contributions.dialogue_prompt_source() is None
    assert (
        pipeline_contributions.tool_only_fallback_message(["read_file"])
        is None
    )
    assert pipeline_contributions.embedding_provider() is None
    assert pipeline_contributions.system_prompt_canaries() == []


# ---------------------------------------------------------------------
# The engine names no product
# ---------------------------------------------------------------------
def test_engine_pipeline_files_never_name_a_product():
    import importlib
    from pathlib import Path

    module_names = [
        "airunner_engine.llm.managers.prompt_builder.per_turn_context",
        "airunner_engine.llm.managers.mixins."
        "generation_response_support",
        "airunner_engine.api.routes.pipeline_config_routes."
        "_stages_meta",
    ]
    for name in module_names:
        module = importlib.import_module(name)
        source = Path(module.__file__).read_text(encoding="utf-8")
        assert "projects." not in source
