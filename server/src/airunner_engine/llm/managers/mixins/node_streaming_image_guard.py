"""Visibility rules for a forced image-generation tool turn."""

from __future__ import annotations


def suppress_forced_image_preamble(owner) -> bool:
    """Return whether visible model text must wait for image generation."""
    tool_name = getattr(owner, "_force_tool", None)
    if not tool_name:
        return False
    try:
        from airunner_engine.llm.core.tool_registry import (
            ToolCategory,
            ToolRegistry,
        )

        tool = ToolRegistry.get(tool_name)
        return bool(tool and tool.category == ToolCategory.IMAGE)
    except Exception:
        return False


__all__ = ["suppress_forced_image_preamble"]
