"""Tool routing heuristics and LLM-assisted classification.

Decomposed into focused modules:

- ``constants`` — module-level trigger/reference tables
- ``heuristics`` — detection helpers (trigger words, terseness)
- ``patterns`` — class-level trigger-word pattern tables
- ``detectors`` — trigger-word detection classmethods
- ``parsing`` — classifier response parsing
- ``streaming`` — streamed classification with thinking support
- ``invocation`` — classification model invocation
- ``classifier`` — the LLM-assisted classification entry point
- ``decision_log`` — JSONL decision logging for classifier training

``ToolClassificationMixin`` is the composed public class; all existing
importers keep working unchanged.
"""

from __future__ import annotations

from airunner_engine.llm.managers.mixins.tool_classification_mixin.classifier import (
    ToolClassificationClassifierMixin,
)
from airunner_engine.llm.managers.mixins.tool_classification_mixin.constants import (
    _LOOKUP_TOOL_CATEGORY,
    _REFUSAL_PATTERNS,
    _TERSE_MAX_WORDS,
)
from airunner_engine.llm.managers.mixins.tool_classification_mixin.decision_log import (
    _decision_log_path,
    _log_classification_decision,
)
from airunner_engine.llm.managers.mixins.tool_classification_mixin.detectors import (
    ToolClassificationDetectorsMixin,
)
from airunner_engine.llm.managers.mixins.tool_classification_mixin.heuristics import (
    _contains_trigger_word,
    _is_terse,
    _looks_like_refusal,
)
from airunner_engine.llm.managers.mixins.tool_classification_mixin.invocation import (
    ToolClassificationInvocationMixin,
)
from airunner_engine.llm.managers.mixins.tool_classification_mixin.parsing import (
    ToolClassificationParsingMixin,
)
from airunner_engine.llm.managers.mixins.tool_classification_mixin.patterns import (
    ToolClassificationPatternsMixin,
)
from airunner_engine.llm.managers.mixins.tool_classification_mixin.streaming import (
    ToolClassificationStreamingMixin,
)
from airunner_engine.llm.pipeline_loader import pipeline_config


class ToolClassificationMixin(
    ToolClassificationPatternsMixin,
    ToolClassificationDetectorsMixin,
    ToolClassificationParsingMixin,
    ToolClassificationStreamingMixin,
    ToolClassificationInvocationMixin,
    ToolClassificationClassifierMixin,
):
    """Classify prompts into tool categories and direct tool routes."""


__all__ = [
    "ToolClassificationClassifierMixin",
    "ToolClassificationDetectorsMixin",
    "ToolClassificationInvocationMixin",
    "ToolClassificationMixin",
    "ToolClassificationParsingMixin",
    "ToolClassificationPatternsMixin",
    "ToolClassificationStreamingMixin",
    "_LOOKUP_TOOL_CATEGORY",
    "_REFUSAL_PATTERNS",
    "_TERSE_MAX_WORDS",
    "_contains_trigger_word",
    "_decision_log_path",
    "_is_terse",
    "_log_classification_decision",
    "_looks_like_refusal",
    "pipeline_config",
]
