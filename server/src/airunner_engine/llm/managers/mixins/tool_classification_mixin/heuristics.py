"""Detection helpers for tool classification (no class state).

These module-level helpers are used both by the classification mixins
and by tool_filtering_mixin.  They depend only on their arguments and
the constant tables in ``constants``.
"""

from __future__ import annotations

import re
from typing import Tuple

from airunner_engine.llm.managers.mixins.tool_classification_mixin.constants import (
    _REFUSAL_PATTERNS,
    _TERSE_MAX_WORDS,
)


def _contains_trigger_word(prompt_lc: str, triggers: Tuple[str, ...]) -> bool:
    """Return True if any *triggers* phrase appears in *prompt_lc* as a
    whole word/phrase match, not merely as a substring.

    Plain ``trigger in prompt_lc`` matching lets a short trigger word
    silently fire inside an unrelated longer word (e.g. the "recent"
    search trigger matching inside "recently", stealing the category
    selection from a more specific and correct "in my email" recall
    trigger present in the same message). ``\\b...\\b`` anchors each
    trigger to word boundaries so "recent" no longer matches
    "recently", while multi-word phrases like "in my email" still
    match as before.
    """
    return any(
        re.search(r"\b" + re.escape(trigger) + r"\b", prompt_lc)
        for trigger in triggers
    )


def _is_terse(prompt: str) -> bool:
    """Return True when *prompt* is short enough to be a follow-up."""
    words = re.findall(r"\b\w+\b", (prompt or "").lower())
    return len(words) <= _TERSE_MAX_WORDS


def _looks_like_refusal(text: str) -> bool:
    """Return True when *text* looks like an LLM safety-filter refusal."""
    return bool(_REFUSAL_PATTERNS.search(text.lower()))
