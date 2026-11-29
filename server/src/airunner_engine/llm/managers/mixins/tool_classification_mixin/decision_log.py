"""JSONL decision logging for LLM tool classification.

Appends one record per classification turn so future classifier
training has prompt/category/tool pairs.  All logging is fail-open:
any error is swallowed and classification never breaks.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence

_DECISION_LOG_FILENAME = "tool_classification_decisions.jsonl"
_DECISION_LOG_ENV_VAR = "AIRUNNER_CLASSIFICATION_DECISION_LOG"


def _configured_log_path(path: Optional[str] = None) -> str:
    """Return the configured log path, or "" when unconfigured."""
    if path:
        return os.path.expanduser(path)
    env_path = os.environ.get(_DECISION_LOG_ENV_VAR, "")
    if env_path:
        return os.path.expanduser(env_path)
    try:
        from airunner_engine.llm.managers.mixins.tool_classification_mixin \
            import pipeline_config

        configured = pipeline_config("TOOL_CLASSIFICATION").get(
            "decision_log_path", ""
        )
    except Exception:
        return ""
    return os.path.expanduser(configured) if configured else ""


def _default_log_path() -> str:
    """Return the default path next to the server log file."""
    try:
        from airunner_engine.settings import AIRUNNER_LOG_FILE

        log_dir = os.path.dirname(AIRUNNER_LOG_FILE)
    except Exception:
        log_dir = ""
    if not log_dir:
        log_dir = os.path.expanduser("~/.local/share/airunner")
    return os.path.join(log_dir, _DECISION_LOG_FILENAME)


def _decision_log_path(path: Optional[str] = None) -> str:
    """Return the effective decision-log path."""
    return _configured_log_path(path) or _default_log_path()


def _resolve_tool_names(categories: Sequence[str]) -> List[str]:
    """Return best-effort tool names for *categories*.

    Maps each category to its registered tools; unknown categories
    and any registry failure resolve to no names (never raises).
    """
    try:
        from airunner_engine.llm.core.tool_registry import (
            ToolCategory,
            ToolRegistry,
        )
    except Exception:
        return []
    names: List[str] = []
    for category in categories:
        try:
            tools = ToolRegistry.get_by_category(ToolCategory(category))
        except Exception:
            continue
        for tool in tools:
            name = getattr(tool, "name", "")
            if name:
                names.append(name)
    return sorted(set(names))


def _build_decision_record(
    prompt: str,
    available_categories: Sequence[str],
    raw_output: str,
    final_categories: Sequence[str],
    selected_tools: Optional[Sequence[str]],
    thinking_chars: int = 0,
) -> Dict[str, Any]:
    """Return one JSON-serializable decision record."""
    if selected_tools is None:
        selected_tools = _resolve_tool_names(final_categories)
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "prompt": prompt,
        "available_categories": list(available_categories),
        "raw_output": raw_output,
        "thinking_chars": thinking_chars,
        "final_categories": list(final_categories),
        "selected_tools": list(selected_tools),
    }


def _append_jsonl(log_path: str, record: Dict[str, Any]) -> str:
    """Append *record* as one JSON line; return *log_path*."""
    log_dir = os.path.dirname(log_path)
    if log_dir:
        os.makedirs(log_dir, mode=0o700, exist_ok=True)
    with open(log_path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record) + "\n")
    return log_path


def _log_classification_decision(
    prompt: str,
    available_categories: Sequence[str],
    raw_output: str,
    final_categories: Sequence[str],
    selected_tools: Optional[Sequence[str]] = None,
    path: Optional[str] = None,
    thinking_chars: int = 0,
) -> Optional[str]:
    """Append one JSONL decision record; never raises.

    Returns the log path on success, None when logging failed.
    """
    try:
        record = _build_decision_record(
            prompt,
            available_categories,
            raw_output,
            final_categories,
            selected_tools,
            thinking_chars,
        )
        return _append_jsonl(_decision_log_path(path), record)
    except Exception:
        return None
