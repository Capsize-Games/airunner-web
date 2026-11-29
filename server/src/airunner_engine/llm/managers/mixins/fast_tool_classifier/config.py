"""Feature flag for the learned fast-path tool classifier.

The fast path is OFF by default: the LLM classifier stays the
routing behavior until a trained model reaches measured parity
and an operator explicitly enables this flag.
"""

from __future__ import annotations

import os

ENV_VAR = "AIRUNNER_FAST_TOOL_CLASSIFIER"
_PIPELINE_SECTION = "TOOL_CLASSIFICATION"
_PIPELINE_KEY = "fast_classifier_enabled"


def is_fast_classifier_enabled() -> bool:
    """Return True only when the fast path is explicitly enabled."""
    raw = os.environ.get(ENV_VAR, "").strip().lower()
    if raw in ("1", "true", "yes", "on"):
        return True
    if raw in ("0", "false", "no", "off"):
        return False
    try:
        from airunner_engine.llm.pipeline_loader import pipeline_config

        return bool(
            pipeline_config(_PIPELINE_SECTION).get(_PIPELINE_KEY, False)
        )
    except Exception:
        return False
