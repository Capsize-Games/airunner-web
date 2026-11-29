#!/usr/bin/env python3
"""Small routing classifiers vs the LLM baseline (prototype).

Trains each candidate on seed labels, scores exact-set
agreement held-out, and records model bytes plus host
RAM/VRAM deltas.  Latency runs only below the shared-box
load gate (``bench.LATENCY_MAX_LOAD``); otherwise the
report records latency as not-run with the measured load.
"""

from __future__ import annotations

import argparse
import importlib
import os
import sys
from typing import Any, Callable, Sequence


def _classifier_package() -> str:
    """Return the importable classifier package name."""
    canonical = "airunner_engine.llm.managers.mixins.fast_tool_classifier"
    try:
        importlib.import_module(canonical)
    except ImportError:
        here = os.path.dirname(os.path.abspath(__file__))
        server = os.path.dirname(here)
        parts = ("src", "airunner_engine", "llm", "managers", "mixins")
        mixins = os.path.normpath(os.path.join(server, *parts))
        sys.path.insert(0, mixins)
        return "fast_tool_classifier"
    return canonical


_PKG = _classifier_package()
bench_mod = importlib.import_module(f"{_PKG}.bench")
classifier_mod = importlib.import_module(f"{_PKG}.classifier")
dataset_mod = importlib.import_module(f"{_PKG}.dataset")
minilm_mod = importlib.import_module(f"{_PKG}.minilm")
train_mod = importlib.import_module(f"{_PKG}.train")


def _package_data_dir() -> str:
    """Return the classifier package's data directory."""
    return os.path.join(
        os.path.dirname(classifier_mod.__file__), "data"
    )


def _file_bytes(path: str) -> int:
    """Return the size of *path* in bytes (0 when missing)."""
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


def _footprint() -> dict[str, Any]:
    """Snapshot current host VRAM and process RSS in MiB."""
    return {
        "vram_mib": bench_mod.read_vram_mib(),
        "rss_mib": bench_mod.read_rss_mib(),
    }


def _maybe_latency(
    predict_one: Callable[[str], list[str]],
    prompts: Sequence[str],
) -> dict[str, Any]:
    """Time predictions, or record not-run with the load."""
    load = bench_mod.read_loadavg_1m()
    if not bench_mod.latency_allowed(load):
        return {"ran": False, "load_1m": load}
    timed = bench_mod.measure_latency_ms(predict_one, prompts)
    timed["ran"] = True
    timed["load_1m"] = load
    return timed


def _run_tfidf(
    train_path: str, heldout: list[Any], workdir: str
) -> dict[str, Any]:
    """Train TF-IDF+LR on seed; score it on held-out prompts."""
    before = _footprint()
    model_path = os.path.join(workdir, "tfidf_model.pkl")
    summary = train_mod.train_model([train_path], model_path)
    model = classifier_mod.FastToolClassifier.load(model_path)
    pairs = [
        (list(item.categories), model.predict(item.prompt))
        for item in heldout
    ]
    return {
        "candidate": "tfidf-logreg",
        "train_examples": summary["num_examples"],
        "train_labels": summary["labels"],
        "model_bytes": _file_bytes(model_path),
        "footprint_before": before,
        "footprint_after": _footprint(),
        "score": bench_mod.score_predictions(pairs),
        "latency": _maybe_latency(
            model.predict, [item.prompt for item in heldout]
        ),
    }


def _minilm_head(
    train_path: str, embedder: Any
) -> tuple[Any, list[str], int]:
    """Train a logreg head on MiniLM seed embeddings."""
    examples = dataset_mod.load_labeled_jsonl([train_path])
    labels = dataset_mod.labels_in(examples)
    vectors = embedder.embed([item.prompt for item in examples])
    head = minilm_mod.train_head(vectors, examples, labels)
    return head, labels, len(examples)


def _minilm_pairs(
    head: Any, labels: Sequence[str], embedder: Any, heldout: list[Any]
) -> list[tuple[list[str], list[str]]]:
    """Return (expected, predicted) pairs for held-out items."""
    vectors = embedder.embed([item.prompt for item in heldout])
    predicted = minilm_mod.predict_with_head(head, labels, vectors)
    return [
        (list(item.categories), pred)
        for item, pred in zip(heldout, predicted)
    ]


def _run_minilm(
    train_path: str, heldout: list[Any], workdir: str
) -> dict[str, Any]:
    """Train a MiniLM-ONNX head on seed; score it held-out."""
    before = _footprint()
    assets = minilm_mod.ensure_assets(os.path.join(workdir, "minilm"))
    embedder = minilm_mod.MiniLMEmbedder(
        assets["model.onnx"], assets["tokenizer.json"]
    )
    after = _footprint()
    head, labels, n_train = _minilm_head(train_path, embedder)
    pairs = _minilm_pairs(head, labels, embedder, heldout)

    def predict_one(prompt: str) -> list[str]:
        """Predict categories for one prompt via ONNX+head."""
        vectors = embedder.embed([prompt])
        return minilm_mod.predict_with_head(head, labels, vectors)[0]

    prompts = [item.prompt for item in heldout]
    return {
        "candidate": "minilm-onnx-logreg",
        "model_id": minilm_mod.MODEL_ID,
        "model_revision": minilm_mod.MODEL_REVISION,
        "train_examples": n_train,
        "train_labels": labels,
        "model_bytes": _minilm_bytes(assets),
        "footprint_before": before,
        "footprint_after": after,
        "score": bench_mod.score_predictions(pairs),
        "latency": _maybe_latency(predict_one, prompts),
    }


def _minilm_bytes(assets: dict[str, str]) -> int:
    """Return the served-asset byte size (model+tokenizer)."""
    return sum(
        _file_bytes(path)
        for name, path in assets.items()
        if name in ("model.onnx", "tokenizer.json")
    )


def _add_path_args(parser: argparse.ArgumentParser) -> None:
    """Add train/heldout/workdir/out path arguments in place."""
    data_dir = _package_data_dir()
    parser.add_argument(
        "--train",
        default=os.path.join(data_dir, "seed.jsonl"),
        help="training labels JSONL (default: seed.jsonl)",
    )
    parser.add_argument(
        "--heldout",
        default=os.path.join(data_dir, "eval_heldout.jsonl"),
        help="held-out labels JSONL",
    )
    parser.add_argument(
        "--workdir",
        default="/tmp/routing-classifier-eval",
        help="models and downloads go here (never the repo)",
    )
    parser.add_argument(
        "--out",
        default="/tmp/routing-classifier-eval/report.json",
        help="where to write the JSON report",
    )


def build_parser() -> argparse.ArgumentParser:
    """Return the harness-script argument parser."""
    parser = argparse.ArgumentParser(
        description="Eval small routing classifiers.",
    )
    parser.add_argument(
        "--candidates",
        default="tfidf,minilm",
        help="comma list of: tfidf, minilm",
    )
    _add_path_args(parser)
    return parser


def _print_results(
    results: list[dict[str, Any]], out: str
) -> None:
    """Print one summary line per candidate plus the out path."""
    for result in results:
        score = result["score"]
        print(
            f"{result['candidate']}: agreement "
            f"{score['n_agree']}/{score['n_total']} = "
            f"{score['agreement']:.4f}; "
            f"model_bytes={result['model_bytes']}"
        )
    print(f"wrote {out}")


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point; returns a process exit code."""
    args = build_parser().parse_args(argv)
    os.makedirs(args.workdir, exist_ok=True)
    heldout = dataset_mod.load_labeled_jsonl([args.heldout])
    runners = {"tfidf": _run_tfidf, "minilm": _run_minilm}
    wanted = [name.strip() for name in args.candidates.split(",")]
    results = [
        runners[name](args.train, heldout, args.workdir)
        for name in wanted
    ]
    report = {
        "heldout_path": args.heldout,
        "heldout_examples": len(heldout),
        "results": results,
    }
    parent = os.path.dirname(os.path.abspath(args.out))
    os.makedirs(parent, exist_ok=True)
    bench_mod.write_report(args.out, report)
    _print_results(results, args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
