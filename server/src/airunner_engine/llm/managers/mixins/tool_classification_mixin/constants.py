"""Module-level constants for tool classification heuristics."""

from __future__ import annotations

import re

# Maps each lookup tool name to its ToolCategory value so that a
# retry/continuation follow-up after a recent lookup can re-enable
# the correct category without re-running the full classifier.
#
# Entries here are engine-generic. A product with its own tool names
# (e.g. a code-execution proxy) contributes its own category mapping
# through ``ExtensionConfig.tool_category_overrides`` instead of the
# engine hardcoding them — see ``lookup_tool_category`` below and
# ``plans/repo-separation.md`` phase 1.
_LOOKUP_TOOL_CATEGORY: dict[str, str] = {
    "get_topic_brief": "search",
    "search_news": "search",
    "search_fastsearch": "search",
    "search_fastsearch_news": "search",
    "get_daily_newspaper": "search",
    "get_my_weather": "system",
    "search_weather": "system",
}


def lookup_tool_category(name: str) -> str | None:
    """Return *name*'s category: engine built-in, then extensions.

    A recent tool call in one of these categories can re-enable it on
    a retry/continuation follow-up without re-running the classifier.
    """
    if name in _LOOKUP_TOOL_CATEGORY:
        return _LOOKUP_TOOL_CATEGORY[name]
    from airunner_engine.extensions.tool_contributions import (
        tool_category,
    )

    return tool_category(name)

# Max word count for a message to be considered "terse."
_TERSE_MAX_WORDS: int = 8

_REFUSAL_PATTERNS = re.compile(
    r"can['\u2019]t\s+engage|hate\s+speech|"
    r"i\s+(?:cannot|can['\u2019]t)\s+(?:help|assist|respond|create|"
    r"generate|provide|engage|participate|comply)|"
    r"i['\u2019]m\s+not\s+(?:able|willing)\s+to|"
    r"against\s+(?:my|our)\s+(?:policy|guidelines|rules)",
    re.IGNORECASE,
)
