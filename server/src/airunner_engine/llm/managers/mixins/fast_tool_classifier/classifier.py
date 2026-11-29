"""Learned fast-path routing interface.

Mirrors the inputs/outputs of
``ToolClassificationMixin._classify_prompt_for_tools`` — a prompt
string in, a list of category strings out — without touching the
existing classify path.  Callers try this first and fall back to
the LLM classifier when it returns None (flag off, no model, or
load failure); the fail-open behavior matches decision logging.

No hand-written trigger lists live here: routing is pure model
inference over word features learned at train time.
"""

from __future__ import annotations

import importlib.util
import os
import pickle
from typing import Any, Optional, Sequence

from .config import (
    is_fast_classifier_enabled,
)

_MODEL_FILENAME = "fast_classifier.pkl"


class FastPathUnavailable(Exception):
    """Raised when the fast path cannot serve a prediction."""


def default_model_path() -> str:
    """Return the default trained-model path next to the seed data."""
    data_dir = os.path.join(os.path.dirname(__file__), "data")
    return os.path.join(data_dir, _MODEL_FILENAME)


def _require_sklearn() -> None:
    """Raise a helpful error when scikit-learn is not installed."""
    if importlib.util.find_spec("sklearn") is None:
        raise FastPathUnavailable(
            "scikit-learn is not installed; install the "
            "'fast-classifier' extra to use the fast path."
        )


class FastToolClassifier:
    """TF-IDF + logistic-regression multi-label routing model."""

    def __init__(self, artifact: dict[str, Any]) -> None:
        self._vectorizer = artifact["vectorizer"]
        self._classifier = artifact["classifier"]
        self._labels = list(artifact["labels"])

    @property
    def labels(self) -> list[str]:
        """Categories this model was trained to emit."""
        return list(self._labels)

    @classmethod
    def load(cls, path: Optional[str] = None) -> "FastToolClassifier":
        """Load a model trained by ``train.py``."""
        _require_sklearn()
        model_path = path or default_model_path()
        try:
            with open(model_path, "rb") as handle:
                artifact = pickle.load(handle)
        except (OSError, ValueError, pickle.UnpicklingError) as exc:
            raise FastPathUnavailable(
                f"cannot load fast classifier model at "
                f"{model_path}: {exc}"
            ) from exc
        try:
            return cls(artifact)
        except (KeyError, TypeError) as exc:
            raise FastPathUnavailable(
                f"unrecognized model artifact at {model_path}: {exc}"
            ) from exc

    def is_available(self) -> bool:
        """Models that constructed successfully can always predict."""
        return True

    def predict(self, prompt: str) -> list[str]:
        """Return predicted categories for *prompt* ([] means none)."""
        return self.predict_batch([prompt])[0]

    def predict_batch(self, prompts: Sequence[str]) -> list[list[str]]:
        """Return one predicted category list per prompt."""
        matrix = self._vectorizer.transform(list(prompts))
        predictions = self._classifier.predict(matrix)
        results: list[list[str]] = []
        for row in predictions:
            results.append(
                [label for label, hit in zip(self._labels, row) if hit]
            )
        return results


_cached_model: Optional[FastToolClassifier] = None
_cached_path: Optional[str] = None


def _cached_classifier(path: Optional[str]) -> FastToolClassifier:
    """Return the cached model, loading it on first use."""
    global _cached_model, _cached_path
    resolved = path or default_model_path()
    if _cached_model is None or _cached_path != resolved:
        _cached_model = FastToolClassifier.load(resolved)
        _cached_path = resolved
    return _cached_model


def try_classify_prompt(
    prompt: str,
    allow_thinking: bool = True,
    model_path: Optional[str] = None,
) -> Optional[list[str]]:
    """Fast-path routing; None when the LLM path should run instead.

    Same inputs/outputs as ``_classify_prompt_for_tools``:
    *prompt* in, category-name list out.  ``allow_thinking`` is
    accepted for signature parity and ignored (no LLM is invoked).
    """
    del allow_thinking
    if not is_fast_classifier_enabled():
        return None
    try:
        return _cached_classifier(model_path).predict(prompt)
    except FastPathUnavailable:
        return None


def reset_cache() -> None:
    """Drop the cached model (tests and model swaps use this)."""
    global _cached_model, _cached_path
    _cached_model = None
    _cached_path = None
