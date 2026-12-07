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
import io
import json
import logging
import os
import zipfile
from typing import Any, Optional, Sequence

from .config import (
    is_fast_classifier_enabled,
)

logger = logging.getLogger(__name__)

_MODEL_FILENAME = "fast_classifier.npz"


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


def _load_safe_artifact(model_path: str) -> dict[str, Any]:
    """Load a classifier artifact via safe JSON/NumPy (allow_pickle=False)."""
    import numpy as np

    if not os.path.exists(model_path):
        raise FastPathUnavailable(
            f"cannot load fast classifier model at {model_path}: file not found"
        )

    if zipfile.is_zipfile(model_path):
        with zipfile.ZipFile(model_path, "r") as zf:
            names = set(zf.namelist())
            if "manifest.json" not in names:
                raise FastPathUnavailable(
                    f"unrecognized archive artifact at {model_path}"
                )
            manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
            idf = np.load(io.BytesIO(zf.read("idf.npy")), allow_pickle=False)
            coef = np.load(io.BytesIO(zf.read("coef.npy")), allow_pickle=False)
            intercept = np.load(
                io.BytesIO(zf.read("intercept.npy")), allow_pickle=False
            )
            return {
                "format": manifest.get("format"),
                "labels": manifest["labels"],
                "vocabulary": manifest["vocabulary"],
                "ngram_range": tuple(manifest.get("ngram_range", (1, 2))),
                "lowercase": bool(manifest.get("lowercase", True)),
                "sublinear_tf": bool(manifest.get("sublinear_tf", True)),
                "idf": idf,
                "coef": coef,
                "intercept": intercept,
            }

    try:
        with open(model_path, "rb") as handle:
            head = handle.read(16)
    except OSError as exc:
        raise FastPathUnavailable(
            f"cannot load fast classifier model at {model_path}: {exc}"
        ) from exc

    # Reject legacy pickle payloads explicitly without unpickling.
    if head.startswith(b"\x80"):
        logger.warning(
            "Legacy pickle artifact at %s cannot be loaded safely; "
            "retrain with fast_tool_classifier.train to migrate to "
            "the JSON/NumPy format.",
            model_path,
        )
        raise FastPathUnavailable(
            f"legacy pickle model at {model_path} is unsupported; "
            "retrain to migrate to JSON/NumPy format"
        )

    try:
        with open(model_path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
        return {
            "format": payload.get("format"),
            "labels": payload["labels"],
            "vocabulary": payload["vocabulary"],
            "ngram_range": tuple(payload.get("ngram_range", (1, 2))),
            "lowercase": bool(payload.get("lowercase", True)),
            "sublinear_tf": bool(payload.get("sublinear_tf", True)),
            "idf": np.asarray(payload["idf"], dtype=np.float64),
            "coef": np.asarray(payload["coef"], dtype=np.float64),
            "intercept": np.asarray(payload["intercept"], dtype=np.float64),
        }
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        raise FastPathUnavailable(
            f"cannot load fast classifier model at {model_path}: {exc}"
        ) from exc


class FastToolClassifier:
    """TF-IDF + logistic-regression multi-label routing model."""

    def __init__(self, artifact: dict[str, Any]) -> None:
        self._labels = list(artifact["labels"])
        if "vectorizer" in artifact and "classifier" in artifact:
            self._vectorizer = artifact["vectorizer"]
            self._classifier = artifact["classifier"]
            self._vocabulary = None
            self._idf = None
            self._coef = None
            self._intercept = None
            self._ngram_range = (1, 2)
            self._lowercase = True
            self._sublinear_tf = True
        else:
            self._vectorizer = None
            self._classifier = None
            self._vocabulary = {
                str(k): int(v) for k, v in artifact["vocabulary"].items()
            }
            self._idf = artifact["idf"]
            self._coef = artifact["coef"]
            self._intercept = artifact["intercept"]
            self._ngram_range = tuple(artifact.get("ngram_range", (1, 2)))
            self._lowercase = bool(artifact.get("lowercase", True))
            self._sublinear_tf = bool(artifact.get("sublinear_tf", True))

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
            artifact = _load_safe_artifact(model_path)
            return cls(artifact)
        except FastPathUnavailable:
            raise
        except (KeyError, TypeError, ValueError) as exc:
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
        if self._vectorizer is not None and self._classifier is not None:
            matrix = self._vectorizer.transform(list(prompts))
            predictions = self._classifier.predict(matrix)
        else:
            import numpy as np
            from sklearn.feature_extraction.text import CountVectorizer
            from sklearn.preprocessing import normalize

            counter = CountVectorizer(
                vocabulary=self._vocabulary,
                lowercase=self._lowercase,
                ngram_range=self._ngram_range,
            )
            matrix = counter.transform(list(prompts)).astype(np.float64)
            if self._sublinear_tf and matrix.nnz:
                np.log(matrix.data, out=matrix.data)
                matrix.data += 1.0
            matrix = matrix.multiply(self._idf).tocsr()
            matrix = normalize(matrix, norm="l2", copy=False)
            scores = np.asarray(matrix.dot(self._coef.T)) + self._intercept
            predictions = (scores > 0).astype(int)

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
