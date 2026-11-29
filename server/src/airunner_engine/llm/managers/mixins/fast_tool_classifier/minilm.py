"""all-MiniLM-L6-v2 ONNX embedding backend for the eval harness.

Embeds prompts with the full-precision ONNX export of
``sentence-transformers/all-MiniLM-L6-v2`` (Apache-2.0, 22.7M
parameters) under onnxruntime CPU, mean-pools with the
attention mask, and trains a scikit-learn one-vs-rest
logistic-regression head on those embeddings.  Used only by
the routing-classifier eval prototype; not wired into any
production path.
"""

from __future__ import annotations

import os
import urllib.request
from typing import Any, Sequence

from .dataset import LabeledExample

#: Pinned model revision (HF commit sha, 2026-06-01).
MODEL_ID = "sentence-transformers/all-MiniLM-L6-v2"
MODEL_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"

#: Local filename -> repo path for each downloaded asset.
ASSETS = {
    "model.onnx": "onnx/model.onnx",
    "tokenizer.json": "tokenizer.json",
    "config.json": "config.json",
}


def asset_url(repo_path: str) -> str:
    """Return the pinned download URL for one repo file."""
    return (
        f"https://huggingface.co/{MODEL_ID}/resolve/"
        f"{MODEL_REVISION}/{repo_path}"
    )


def ensure_assets(cache_dir: str) -> dict[str, str]:
    """Download missing assets into *cache_dir*; map name->path."""
    os.makedirs(cache_dir, exist_ok=True)
    paths: dict[str, str] = {}
    for filename, repo_path in ASSETS.items():
        dest = os.path.join(cache_dir, filename)
        if not os.path.exists(dest):
            urllib.request.urlretrieve(asset_url(repo_path), dest)
        paths[filename] = dest
    return paths


def mean_pool(
    token_embeddings: Any, attention_mask: Any
) -> Any:
    """Mean-pool token embeddings over unmasked positions."""
    numpy = _require_numpy()
    mask = numpy.expand_dims(attention_mask, -1)
    masked = token_embeddings * mask
    summed = masked.sum(axis=1)
    counts = numpy.clip(mask.sum(axis=1), 1e-9, None)
    return summed / counts


def train_head(
    embeddings: Any,
    examples: Sequence[LabeledExample],
    labels: Sequence[str],
) -> Any:
    """Fit one-vs-rest logistic regression on *embeddings*."""
    LogisticRegression, OneVsRestClassifier = _require_sklearn()
    index = {label: pos for pos, label in enumerate(labels)}
    targets = []
    for example in examples:
        row = [0] * len(labels)
        for category in example.categories:
            if category in index:
                row[index[category]] = 1
        targets.append(row)
    head = OneVsRestClassifier(LogisticRegression(max_iter=2000))
    head.fit(embeddings, targets)
    return head


def predict_with_head(
    head: Any, labels: Sequence[str], embeddings: Any
) -> list[list[str]]:
    """Return one category list per embedding row."""
    results: list[list[str]] = []
    for row in head.predict(embeddings):
        results.append(
            [label for label, hit in zip(labels, row) if hit]
        )
    return results


class MiniLMEmbedder:
    """CPU ONNX session for MiniLM sentence embeddings."""

    def __init__(
        self, model_path: str, tokenizer_path: str
    ) -> None:
        onnxruntime = _require_onnxruntime()
        tokenizer_cls = _require_tokenizer()
        self._session = onnxruntime.InferenceSession(
            model_path, providers=["CPUExecutionProvider"]
        )
        self._tokenizer = tokenizer_cls.from_file(tokenizer_path)
        inputs = self._session.get_inputs()
        self._input_names = [item.name for item in inputs]

    def embed(self, prompts: Sequence[str]) -> Any:
        """Return one L2-normalized embedding row per prompt."""
        numpy = _require_numpy()
        encoded = self._tokenizer.encode_batch(list(prompts))
        max_len = max(len(item.ids) for item in encoded)
        feeds = self._build_feeds(encoded, max_len)
        hidden = self._session.run(None, feeds)[0]
        pooled = mean_pool(hidden, feeds["attention_mask"])
        norms = numpy.linalg.norm(pooled, axis=1, keepdims=True)
        return pooled / numpy.clip(norms, 1e-9, None)

    def _build_feeds(
        self, encoded: Any, max_len: int
    ) -> dict[str, Any]:
        """Pad one encoded batch into int64 ONNX feed dicts."""
        numpy = _require_numpy()
        ids = []
        masks = []
        for item in encoded:
            pad = max_len - len(item.ids)
            ids.append(item.ids + [0] * pad)
            masks.append([1] * len(item.ids) + [0] * pad)
        feeds = {
            "input_ids": numpy.array(ids, dtype=numpy.int64),
            "attention_mask": numpy.array(
                masks, dtype=numpy.int64
            ),
        }
        if "token_type_ids" in self._input_names:
            feeds["token_type_ids"] = numpy.zeros_like(
                feeds["input_ids"]
            )
        return feeds


def _require_numpy() -> Any:
    """Import numpy lazily; raise a clear error when missing."""
    try:
        import numpy
    except ImportError as exc:
        raise RuntimeError(
            "numpy is not installed; install it to run the "
            "MiniLM eval backend."
        ) from exc
    return numpy


def _require_onnxruntime() -> Any:
    """Import onnxruntime lazily; raise when missing."""
    try:
        import onnxruntime
    except ImportError as exc:
        raise RuntimeError(
            "onnxruntime is not installed; install it to run "
            "the MiniLM eval backend."
        ) from exc
    return onnxruntime


def _require_tokenizer() -> Any:
    """Import the fast Tokenizer class lazily; raise if missing."""
    try:
        from tokenizers import Tokenizer
    except ImportError as exc:
        raise RuntimeError(
            "tokenizers is not installed; install it to run "
            "the MiniLM eval backend."
        ) from exc
    return Tokenizer


def _require_sklearn() -> Any:
    """Import sklearn pieces lazily; raise when missing."""
    try:
        from sklearn.linear_model import LogisticRegression
        from sklearn.multiclass import OneVsRestClassifier
    except ImportError as exc:
        raise RuntimeError(
            "scikit-learn is not installed; install the "
            "'fast-classifier' extra to train."
        ) from exc
    return LogisticRegression, OneVsRestClassifier
