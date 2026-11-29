"""Agreement harness for the fast-path classifier.

Reports how often a trained model agrees with a labeled JSONL
file (exact set match on categories), so the production swap can
be gated on measured parity with the LLM path::

    python -m <pkg>.eval model.pkl labels.jsonl
"""

from __future__ import annotations

import argparse
import json
from typing import Any, Sequence

from .classifier import (
    FastToolClassifier,
)
from .dataset import (
    load_labeled_jsonl,
)


def _prf(
    agreed: int, predicted: int, expected: int
) -> tuple[float, float, float]:
    """Return (precision, recall, F1) for one label's counts."""
    precision = agreed / predicted if predicted else 0.0
    recall = agreed / expected if expected else 0.0
    if precision + recall:
        f1 = 2 * precision * recall / (precision + recall)
    else:
        f1 = 0.0
    return precision, recall, f1


def evaluate(
    model_path: str,
    labels_path: str,
    max_mismatches: int = 10,
) -> dict[str, Any]:
    """Compare model predictions against labeled JSONL; no side fx."""
    model = FastToolClassifier.load(model_path)
    examples = load_labeled_jsonl([labels_path])
    per_label: dict[str, dict[str, int]] = {}
    n_agree = 0
    mismatches: list[dict[str, Any]] = []
    for example in examples:
        predicted = model.predict(example.prompt)
        if set(predicted) == set(example.categories):
            n_agree += 1
        elif len(mismatches) < max_mismatches:
            mismatches.append(
                {
                    "prompt": example.prompt,
                    "expected": sorted(example.categories),
                    "predicted": sorted(predicted),
                }
            )
        expected_set = set(example.categories)
        predicted_set = set(predicted)
        for label in expected_set | predicted_set:
            counts = per_label.setdefault(
                label, {"agreed": 0, "predicted": 0, "expected": 0}
            )
            counts["predicted"] += label in predicted_set
            counts["expected"] += label in expected_set
            counts["agreed"] += label in (expected_set & predicted_set)
    total = len(examples)
    report: dict[str, Any] = {
        "model_path": model_path,
        "labels_path": labels_path,
        "n_total": total,
        "n_agree": n_agree,
        "agreement": (n_agree / total) if total else 0.0,
        "per_label": {},
        "mismatches": mismatches,
    }
    for label in sorted(per_label):
        counts = per_label[label]
        precision, recall, f1 = _prf(
            counts["agreed"], counts["predicted"], counts["expected"]
        )
        report["per_label"][label] = {
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "n_expected": counts["expected"],
            "n_predicted": counts["predicted"],
        }
    return report


def build_parser() -> argparse.ArgumentParser:
    """Return the eval-script argument parser."""
    parser = argparse.ArgumentParser(
        description="Evaluate fast-classifier agreement.",
    )
    parser.add_argument("model", help="trained model pickle path")
    parser.add_argument("labels", help="labeled JSONL path")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point; returns a process exit code."""
    args = build_parser().parse_args(argv)
    report = evaluate(args.model, args.labels)
    print(
        f"agreement: {report['n_agree']}/{report['n_total']} = "
        f"{report['agreement']:.4f}"
    )
    for label, stats in report["per_label"].items():
        print(
            f"  {label}: P={stats['precision']:.3f} "
            f"R={stats['recall']:.3f} F1={stats['f1']:.3f} "
            f"(expected {stats['n_expected']}, "
            f"predicted {stats['n_predicted']})"
        )
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
