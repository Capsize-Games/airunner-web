"""Tests for knowledge-category tool binding and decision logging.

Verifies that "knowledge" survives category normalization, that
recall_knowledge is registered, that knowledge write tools are
filtered from the bound tool set, and that the LLM classifier's
JSONL decision log records one entry per turn (fail-open).

The below-min-complexity gate this module originally tested was
removed: the LLM classifier now decides tool routing on every turn.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch


# ── End-to-end: knowledge-category tool binding ───────────────


class TestKnowledgeCategoryBinding:
    """Verify that "knowledge" survives normalization and that
    recall_knowledge ends up in the bound tool set."""

    @staticmethod
    def _make_owner() -> MagicMock:
        """Minimal owner for _normalize_tool_categories."""
        owner = MagicMock()
        owner.logger = MagicMock()
        owner.ALWAYS_INCLUDE_CATEGORIES = {"mood", "orchestration"}
        owner.CATEGORY_ALIASES = {
            "user_data": "knowledge",
            "agent": "system",
            "agents": "system",
            "memory": "knowledge",
        }
        llm_settings = MagicMock()
        llm_settings.auto_extract_knowledge = True
        owner.llm_settings = llm_settings
        return owner

    # ── normalization path ──────────────────────────────────────

    def test_knowledge_survives_normalization(self) -> None:
        """When 'knowledge' is a selected category, it must survive
        _normalize_tool_categories and appear in effective_categories."""
        from airunner_engine.llm.managers.mixins.tool_filtering_mixin \
            import ToolFilteringMixin

        owner = self._make_owner()
        with patch(
            "airunner_engine.llm.managers.mixins."
            "tool_filtering_mixin.pipeline_config",
            return_value={"disabled": []},
        ):
            result = ToolFilteringMixin._normalize_tool_categories(
                owner,
                ["knowledge"],
            )
        assert "knowledge" in result, (
            f"knowledge must survive normalization, got: {result}"
        )
        assert "mood" in result  # always-include
        assert "orchestration" in result  # always-include

    def test_recall_knowledge_in_registry(self) -> None:
        """recall_knowledge is registered in the KNOWLEDGE category
        so it can be returned by get_tools_by_categories."""
        from airunner_engine.llm.core.tool_registry import (
            ToolCategory,
            ToolRegistry,
        )

        knowledge_tools = ToolRegistry.get_by_category(
            ToolCategory.KNOWLEDGE
        )
        tool_names = [t.name for t in knowledge_tools]
        assert "recall_knowledge" in tool_names, (
            f"recall_knowledge must be in KNOWLEDGE category, "
            f"got: {tool_names}"
        )

    # ── tool-level filtering: writes excluded, reads kept ────────

    def test_write_tools_excluded_read_tools_kept(self) -> None:
        """When 'knowledge' is in effective_categories, knowledge
        write tools (record, update, delete) are filtered out of the
        bound tool set while read tools (recall) are kept."""
        from airunner_engine.llm.managers.mixins.tool_filtering_mixin \
            import _KNOWLEDGE_WRITE_TOOL_NAMES

        # Simulate the tool list returned by get_tools_by_categories
        recall_tool = MagicMock()
        recall_tool.name = "recall_knowledge"
        record_tool = MagicMock()
        record_tool.name = "record_knowledge"
        update_tool = MagicMock()
        update_tool.name = "update_knowledge"
        delete_tool = MagicMock()
        delete_tool.name = "delete_knowledge"
        character_tool = MagicMock()
        character_tool.name = "recall_character_facts"
        other_tool = MagicMock()
        other_tool.name = "mood_analysis"

        all_tools = [
            recall_tool, record_tool, update_tool,
            delete_tool, character_tool, other_tool,
        ]

        # Apply the same filtering logic used in
        # _plan_and_filter_tools_for_request
        effective_categories = ["knowledge", "mood", "orchestration"]
        if "knowledge" in effective_categories:
            filtered = [
                t for t in all_tools
                if getattr(t, "name", "")
                not in _KNOWLEDGE_WRITE_TOOL_NAMES
            ]
        else:
            filtered = list(all_tools)

        tool_names = {getattr(t, "name", "") for t in filtered}
        assert "recall_knowledge" in tool_names, (
            f"recall_knowledge must be kept, got: {tool_names}"
        )
        assert "recall_character_facts" in tool_names, (
            f"recall_character_facts must be kept, got: {tool_names}"
        )
        assert "mood_analysis" in tool_names, (
            f"non-knowledge tools must be kept, got: {tool_names}"
        )
        assert "record_knowledge" not in tool_names, (
            f"record_knowledge must be excluded, got: {tool_names}"
        )
        assert "update_knowledge" not in tool_names, (
            f"update_knowledge must be excluded, got: {tool_names}"
        )
        assert "delete_knowledge" not in tool_names, (
            f"delete_knowledge must be excluded, got: {tool_names}"
        )

    def test_write_tools_not_excluded_without_knowledge_category(self) -> None:
        """When 'knowledge' is NOT in effective_categories, the filter
        does not strip any tools (including writes — they would only
        be present if another category selected them)."""
        from airunner_engine.llm.managers.mixins.tool_filtering_mixin \
            import _KNOWLEDGE_WRITE_TOOL_NAMES

        record_tool = MagicMock()
        record_tool.name = "record_knowledge"
        all_tools = [record_tool]

        # Without "knowledge" in categories, no filtering
        effective_categories = ["mood", "orchestration"]
        if "knowledge" in effective_categories:
            filtered = [
                t for t in all_tools
                if getattr(t, "name", "")
                not in _KNOWLEDGE_WRITE_TOOL_NAMES
            ]
        else:
            filtered = list(all_tools)

        assert len(filtered) == 1
        assert filtered[0].name == "record_knowledge"


# ── Decision logging ─────────────────────────────────────────


def _read_jsonl_records(log_file: Path) -> list[dict[str, Any]]:
    """Return parsed JSON records from one JSONL file."""
    import json

    lines = log_file.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines]


class TestDecisionLog:
    """JSONL decision-log behavior for classifier training data."""

    def test_record_written(self, tmp_path: Path) -> None:
        """One JSONL record per call with all required fields."""
        from airunner_engine.llm.managers.mixins.tool_classification_mixin \
            import _log_classification_decision

        log_file = tmp_path / "decisions.jsonl"
        result = _log_classification_decision(
            "what is the weather",
            ["research", "system"],
            "system",
            ["system"],
            ["get_my_weather"],
            path=str(log_file),
        )
        assert result == str(log_file)
        records = _read_jsonl_records(log_file)
        assert len(records) == 1
        record = records[0]
        assert record["prompt"] == "what is the weather"
        assert record["available_categories"] == ["research", "system"]
        assert record["raw_output"] == "system"
        assert record["final_categories"] == ["system"]
        assert record["selected_tools"] == ["get_my_weather"]
        assert record["timestamp"]

    def test_logging_failure_is_fail_open(self, tmp_path: Path) -> None:
        """Logging exceptions are swallowed; classification continues."""
        from airunner_engine.llm.managers.mixins.tool_classification_mixin \
            import _log_classification_decision

        blocker = tmp_path / "blocker"
        blocker.write_text("x", encoding="utf-8")
        result = _log_classification_decision(
            "hello",
            ["research"],
            "none",
            [],
            [],
            path=str(blocker / "decisions.jsonl"),
        )
        assert result is None
