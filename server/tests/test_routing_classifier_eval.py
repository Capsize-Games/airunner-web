"""Focused tests for the routing-classifier eval prototype."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from airunner_engine.llm.managers.mixins.fast_tool_classifier import (
    bench as bench_mod,
)
from airunner_engine.llm.managers.mixins.fast_tool_classifier import (
    dataset as dataset_mod,
)
from airunner_engine.llm.managers.mixins.fast_tool_classifier import (
    minilm as minilm_mod,
)

#: Held-out provenance key -> repo-relative source test file.
HELDOUT_SOURCES = {
    "fast_lane_gate": "server/tests/test_fast_lane_gate.py",
    "code_mode_category": (
        "server/src/airunner_engine/tests/unit/"
        "test_code_mode_tool_category.py"
    ),
    "agent_mood_eval": "server/tests/eval/test_agent_mood_eval.py",
}


def _repo_root() -> Path:
    """Return the repo root above this test file."""
    return Path(__file__).resolve().parents[2]


def _data_dir() -> Path:
    """Return the classifier package's data directory."""
    module = Path(dataset_mod.__file__).resolve()
    return module.parent / "data"


def _heldout_records() -> list[dict[str, Any]]:
    """Return the raw held-out JSONL records."""
    path = _data_dir() / "eval_heldout.jsonl"
    with open(path, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def _collapse(text: str) -> str:
    """Collapse all whitespace runs to single spaces."""
    return " ".join(text.split())


def test_heldout_loads_with_known_labels() -> None:
    """Held-out labels load and cover every known category."""
    examples = dataset_mod.load_labeled_jsonl(
        [str(_data_dir() / "eval_heldout.jsonl")]
    )
    assert len(examples) >= 20
    seen: set[str] = set()
    for example in examples:
        assert set(example.categories) <= set(
            dataset_mod.AVAILABLE_CATEGORIES
        )
        seen.update(example.categories)
    assert seen == set(dataset_mod.AVAILABLE_CATEGORIES)


def test_heldout_disjoint_from_seed() -> None:
    """No held-out prompt repeats a training-seed prompt."""
    seed = dataset_mod.load_labeled_jsonl(
        [str(_data_dir() / "seed.jsonl")]
    )
    seed_prompts = {item.prompt for item in seed}
    heldout = dataset_mod.load_labeled_jsonl(
        [str(_data_dir() / "eval_heldout.jsonl")]
    )
    overlap = seed_prompts & {item.prompt for item in heldout}
    assert overlap == set()


def test_heldout_provenance_verbatim() -> None:
    """Every held-out prompt appears in its source test file."""
    root = _repo_root()
    texts = {}
    for key, rel in HELDOUT_SOURCES.items():
        texts[key] = _collapse((root / rel).read_text(encoding="utf-8"))
    for record in _heldout_records():
        prompt = _collapse(record["prompt"])
        assert prompt in texts[record["source"]], record["prompt"]


def test_latency_gate_threshold() -> None:
    """Loads below 4.0 allow latency; 4.0+ do not."""
    assert bench_mod.latency_allowed(3.99) is True
    assert bench_mod.latency_allowed(4.0) is False
    assert bench_mod.latency_allowed(11.7) is False


def test_latency_gate_none_load() -> None:
    """An unreadable load average forbids latency runs."""
    assert bench_mod.latency_allowed(None) is False


def test_score_predictions_toy() -> None:
    """Agreement counts exact set matches on toy pairs."""
    report = bench_mod.score_predictions(
        [(["math"], ["math"]), (["recall"], []), ([], [])]
    )
    assert report["n_total"] == 3
    assert report["n_agree"] == 2
    assert report["agreement"] == pytest.approx(2 / 3)
    assert report["per_label"]["math"]["f1"] == pytest.approx(1.0)
    assert len(report["mismatches"]) == 1


def test_mean_pool_matches_hand_computation() -> None:
    """Mean pooling averages unmasked rows only."""
    numpy = pytest.importorskip("numpy")
    hidden = numpy.array([[[1.0, 2.0], [3.0, 4.0], [9.0, 9.0]]])
    mask = numpy.array([[1, 1, 0]])
    pooled = minilm_mod.mean_pool(hidden, mask)
    assert pooled.shape == (1, 2)
    assert pooled[0].tolist() == pytest.approx([2.0, 3.0])


def test_minilm_asset_urls_pin_revision() -> None:
    """Asset URLs resolve files at the pinned model revision."""
    url = minilm_mod.asset_url("onnx/model.onnx")
    assert url == (
        "https://huggingface.co/"
        f"{minilm_mod.MODEL_ID}/resolve/"
        f"{minilm_mod.MODEL_REVISION}/onnx/model.onnx"
    )
    assert len(minilm_mod.MODEL_REVISION) == 40


def test_write_report_roundtrip(tmp_path: Path) -> None:
    """Reports write as JSON and read back identically."""
    out = str(tmp_path / "report.json")
    report = {"n_total": 2, "nested": {"f1": 0.5}}
    assert bench_mod.write_report(out, report) == out
    with open(out, encoding="utf-8") as handle:
        assert json.load(handle) == report
