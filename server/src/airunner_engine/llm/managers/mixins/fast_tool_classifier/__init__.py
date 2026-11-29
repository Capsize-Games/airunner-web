"""Learned fast path for tool routing (scaffold, OFF by default).

This package will eventually replace the trigger-table
routing machinery with a trained classifier.  Until measured
parity is demonstrated, the LLM classify path stays the
behavior: nothing here is wired into it, and
:func:`try_classify_prompt` returns None unless the flag in
:mod:`config` is explicitly enabled.
"""

from __future__ import annotations

from typing import Any

from .classifier import (
    FastPathUnavailable,
    FastToolClassifier,
    default_model_path,
    reset_cache,
    try_classify_prompt,
)
from .config import (
    is_fast_classifier_enabled,
)
from .dataset import (
    AVAILABLE_CATEGORIES,
    LabeledExample,
    labels_in,
    load_labeled_jsonl,
    parse_record,
)

__all__ = [
    "AVAILABLE_CATEGORIES",
    "FastPathUnavailable",
    "FastToolClassifier",
    "LabeledExample",
    "default_model_path",
    "evaluate",
    "is_fast_classifier_enabled",
    "labels_in",
    "load_labeled_jsonl",
    "parse_record",
    "reset_cache",
    "train_model",
    "try_classify_prompt",
]


def __getattr__(name: str) -> Any:
    """Lazily expose train/eval entry points (keeps CLI runs quiet)."""
    if name == "evaluate":
        from . import (
            eval as _eval,
        )

        return _eval.evaluate
    if name == "train_model":
        from . import (
            train as _train,
        )

        return _train.train_model
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
