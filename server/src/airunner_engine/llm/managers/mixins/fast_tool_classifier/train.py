"""Train the fast-path classifier (CPU-only scikit-learn).

Trains TF-IDF + one-vs-rest logistic regression on seed JSONL now
and on logged LLM-decision JSONL later, through the one shared
loader in ``dataset.py``::

    python -m <pkg>.train seed.jsonl -o fast_classifier.pkl
    python -m <pkg>.train seed.jsonl decisions.jsonl -o model.pkl
"""

from __future__ import annotations

import argparse
import os
import pickle
from datetime import datetime, timezone
from typing import Any, Sequence

from .dataset import (
    LabeledExample,
    labels_in,
    load_labeled_jsonl,
)


def _require_sklearn() -> Any:
    """Import sklearn lazily; raise a clear error when missing."""
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.linear_model import LogisticRegression
        from sklearn.multiclass import OneVsRestClassifier
    except ImportError as exc:
        raise RuntimeError(
            "scikit-learn is not installed; install the "
            "'fast-classifier' extra to train."
        ) from exc
    return TfidfVectorizer, LogisticRegression, OneVsRestClassifier


def _label_matrix(
    examples: Sequence[LabeledExample],
    labels: Sequence[str],
) -> list[list[int]]:
    """Return the multi-label indicator matrix for *examples*."""
    index = {label: pos for pos, label in enumerate(labels)}
    matrix: list[list[int]] = []
    for example in examples:
        row = [0] * len(labels)
        for category in example.categories:
            if category in index:
                row[index[category]] = 1
        matrix.append(row)
    return matrix


def train_model(
    seed_paths: Sequence[str],
    output_path: str,
    decision_log_paths: Sequence[str] = (),
    min_examples: int = 1,
) -> dict[str, Any]:
    """Train on seed (+ optional decision-log) JSONL; save artifact.

    Returns a summary dict describing the trained model.
    """
    examples = load_labeled_jsonl(
        [*seed_paths, *decision_log_paths]
    )
    if len(examples) < min_examples:
        raise ValueError(
            f"need at least {min_examples} labeled examples, "
            f"got {len(examples)}"
        )
    labels = labels_in(examples)
    if not labels:
        raise ValueError("no positive labels in training data")
    tfidf_cls, logreg_cls, ovr_cls = _require_sklearn()
    vectorizer = tfidf_cls(
        lowercase=True,
        ngram_range=(1, 2),
        sublinear_tf=True,
        min_df=1,
    )
    features = vectorizer.fit_transform(
        [example.prompt for example in examples]
    )
    classifier = ovr_cls(
        logreg_cls(max_iter=2000, C=10.0, class_weight="balanced")
    )
    classifier.fit(features, _label_matrix(examples, labels))
    artifact = {
        "format": "fast_tool_classifier/1",
        "vectorizer": vectorizer,
        "classifier": classifier,
        "labels": labels,
        "num_examples": len(examples),
        "trained_at": datetime.now(timezone.utc).isoformat(),
    }
    parent = os.path.dirname(os.path.abspath(output_path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(output_path, "wb") as handle:
        pickle.dump(artifact, handle)
    return {
        "output_path": output_path,
        "num_examples": len(examples),
        "labels": labels,
        "num_features": len(vectorizer.vocabulary_),
    }


def build_parser() -> argparse.ArgumentParser:
    """Return the training-script argument parser."""
    parser = argparse.ArgumentParser(
        description="Train the fast-path tool classifier.",
    )
    parser.add_argument(
        "inputs",
        nargs="+",
        help="seed and/or decision-log JSONL files",
    )
    parser.add_argument(
        "-o",
        "--output",
        required=True,
        help="where to write the model pickle",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point; returns a process exit code."""
    args = build_parser().parse_args(argv)
    summary = train_model(args.inputs, args.output)
    print(
        f"trained on {summary['num_examples']} examples; "
        f"labels={','.join(summary['labels'])}; "
        f"features={summary['num_features']}; "
        f"wrote {summary['output_path']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
