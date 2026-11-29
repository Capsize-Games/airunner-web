"""Unit tests for the learned fast-path tool classifier scaffold."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from airunner_engine.llm.managers.mixins.fast_tool_classifier import (
    classifier as classifier_mod,
)
from airunner_engine.llm.managers.mixins.fast_tool_classifier import (
    config as config_mod,
)
from airunner_engine.llm.managers.mixins.fast_tool_classifier import (
    dataset as dataset_mod,
)
from airunner_engine.llm.managers.mixins.fast_tool_classifier import (
    eval as eval_mod,
)
from airunner_engine.llm.managers.mixins.fast_tool_classifier import (
    train as train_mod,
)

TINY_FIXTURE: list[tuple[str, list[str]]] = [
    ("calculate eigenvalues matrix determinant", ["math"]),
    ("solve quadratic equation polynomial", ["math"]),
    ("schedule dentist appointment calendar reminder", ["system"]),
    ("weather forecast rain temperature tomorrow", ["system"]),
    ("remember conversation yesterday email inbox", ["recall"]),
    ("what did we discuss last week transcript", ["recall"]),
    ("hello how are you today", []),
    ("tell me a funny joke story", []),
]


def _write_labels(path: Path, rows: list[tuple[str, list[str]]]) -> str:
    """Write a labeled JSONL fixture; return its path string."""
    with open(path, "w", encoding="utf-8") as handle:
        for prompt, categories in rows:
            handle.write(json.dumps({
                "prompt": prompt,
                "available_categories": list(
                    dataset_mod.AVAILABLE_CATEGORIES
                ),
                "final_categories": categories,
                "selected_tools": [],
            }) + "\n")
    return str(path)


def _train_fixture_model(tmp_path: Path) -> tuple[str, str]:
    """Train on the tiny fixture; return (model_path, labels_path)."""
    labels_path = _write_labels(tmp_path / "labels.jsonl", TINY_FIXTURE)
    model_path = str(tmp_path / "model.pkl")
    train_mod.train_model([labels_path], model_path)
    return model_path, labels_path


# =========================================================================
# Config flag: OFF by default
# =========================================================================


def test_flag_defaults_off(monkeypatch: pytest.MonkeyPatch) -> None:
    """With no env var and empty pipeline config, flag is off."""
    monkeypatch.delenv(config_mod.ENV_VAR, raising=False)
    with patch(
        "airunner_engine.llm.pipeline_loader.pipeline_config",
        return_value={},
    ):
        assert config_mod.is_fast_classifier_enabled() is False


def test_flag_enabled_via_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Setting the env var enables the fast path."""
    monkeypatch.setenv(config_mod.ENV_VAR, "1")
    assert config_mod.is_fast_classifier_enabled() is True


def test_flag_disabled_via_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """An explicit false env var disables even with config set."""
    monkeypatch.setenv(config_mod.ENV_VAR, "false")
    with patch(
        "airunner_engine.llm.pipeline_loader.pipeline_config",
        return_value={"fast_classifier_enabled": True},
    ):
        assert config_mod.is_fast_classifier_enabled() is False


# =========================================================================
# Routing interface shape + fail-open behavior
# =========================================================================


def test_try_classify_none_when_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Flag off means None so the caller runs the LLM path."""
    monkeypatch.delenv(config_mod.ENV_VAR, raising=False)
    classifier_mod.reset_cache()
    with patch(
        "airunner_engine.llm.pipeline_loader.pipeline_config",
        return_value={},
    ):
        assert classifier_mod.try_classify_prompt("hello") is None


def test_try_classify_none_when_model_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Flag on but no model file still fails open to the LLM path."""
    monkeypatch.setenv(config_mod.ENV_VAR, "1")
    classifier_mod.reset_cache()
    try:
        result = classifier_mod.try_classify_prompt(
            "hello", model_path=str(tmp_path / "nope.pkl")
        )
    finally:
        classifier_mod.reset_cache()
    assert result is None


def test_predict_returns_category_list(tmp_path: Path) -> None:
    """A trained model returns a list of known category strings."""
    model_path, _ = _train_fixture_model(tmp_path)
    model = classifier_mod.FastToolClassifier.load(model_path)
    assert model.is_available() is True
    predicted = model.predict("calculate matrix determinant")
    assert isinstance(predicted, list)
    assert all(isinstance(item, str) for item in predicted)
    assert set(predicted) <= set(model.labels)
    assert set(predicted) <= set(dataset_mod.AVAILABLE_CATEGORIES)


def test_load_missing_model_raises(tmp_path: Path) -> None:
    """Loading a nonexistent model raises FastPathUnavailable."""
    with pytest.raises(classifier_mod.FastPathUnavailable):
        classifier_mod.FastToolClassifier.load(
            str(tmp_path / "missing.pkl")
        )


# =========================================================================
# Shared loader: seed + decision-log shapes
# =========================================================================


def test_loader_reads_decision_log_shape(tmp_path: Path) -> None:
    """Full decision-log records (timestamp/raw_output) load fine."""
    path = tmp_path / "decisions.jsonl"
    path.write_text(
        json.dumps({
            "timestamp": "2026-01-01T00:00:00+00:00",
            "prompt": "what is the weather",
            "available_categories": ["research", "system"],
            "raw_output": "system",
            "final_categories": ["system"],
            "selected_tools": ["get_my_weather"],
        }) + "\n",
        encoding="utf-8",
    )
    examples = dataset_mod.load_labeled_jsonl([str(path)])
    assert len(examples) == 1
    assert examples[0].prompt == "what is the weather"
    assert examples[0].categories == ("system",)
    assert examples[0].tools == ("get_my_weather",)


def test_loader_reads_seed_shape(tmp_path: Path) -> None:
    """Seed records (source, no timestamp) load through one loader."""
    path = tmp_path / "seed.jsonl"
    path.write_text(
        json.dumps({
            "prompt": "hello",
            "available_categories": ["research"],
            "final_categories": [],
            "selected_tools": [],
            "source": "triggers",
        }) + "\n",
        encoding="utf-8",
    )
    examples = dataset_mod.load_labeled_jsonl([str(path)])
    assert len(examples) == 1
    assert examples[0].categories == ()


def test_loader_skips_bad_lines_and_normalizes(
    tmp_path: Path,
) -> None:
    """Bad JSON/blanks/empty prompts are skipped; labels normalized."""
    path = tmp_path / "messy.jsonl"
    path.write_text(
        "\n"
        "not json at all\n"
        + json.dumps({"prompt": "  "}) + "\n"
        + json.dumps({
            "prompt": "hi",
            "final_categories": ["None", " Math ", "math", 7],
        }) + "\n",
        encoding="utf-8",
    )
    examples = dataset_mod.load_labeled_jsonl([str(path)])
    assert len(examples) == 1
    assert examples[0].categories == ("math",)


# =========================================================================
# Training converges on a tiny fixture
# =========================================================================


def test_training_converges_on_tiny_fixture(
    tmp_path: Path,
) -> None:
    """Train-set agreement reaches 100% on separable toy data."""
    model_path, labels_path = _train_fixture_model(tmp_path)
    model = classifier_mod.FastToolClassifier.load(model_path)
    examples = dataset_mod.load_labeled_jsonl([labels_path])
    assert len(examples) == len(TINY_FIXTURE)
    for example in examples:
        assert set(model.predict(example.prompt)) == set(
            example.categories
        ), f"mismatch on {example.prompt!r}"


def test_training_rejects_empty_data(tmp_path: Path) -> None:
    """Training with no usable examples raises ValueError."""
    labels_path = tmp_path / "empty.jsonl"
    labels_path.write_text("\n", encoding="utf-8")
    with pytest.raises(ValueError):
        train_mod.train_model(
            [str(labels_path)], str(tmp_path / "model.pkl")
        )


def test_training_summary_shape(tmp_path: Path) -> None:
    """train_model returns output path, counts, and label list."""
    labels_path = _write_labels(
        tmp_path / "labels.jsonl", TINY_FIXTURE
    )
    summary: dict[str, Any] = train_mod.train_model(
        [labels_path], str(tmp_path / "model.pkl")
    )
    assert summary["num_examples"] == len(TINY_FIXTURE)
    assert summary["labels"] == ["math", "recall", "system"]
    assert summary["num_features"] > 0
    assert Path(summary["output_path"]).exists()


# =========================================================================
# Eval harness computes agreement
# =========================================================================


def test_eval_full_agreement(tmp_path: Path) -> None:
    """Eval on training labels reports 1.0 agreement."""
    model_path, labels_path = _train_fixture_model(tmp_path)
    report = eval_mod.evaluate(model_path, labels_path)
    assert report["n_total"] == len(TINY_FIXTURE)
    assert report["n_agree"] == len(TINY_FIXTURE)
    assert report["agreement"] == pytest.approx(1.0)
    assert report["mismatches"] == []
    assert report["per_label"]["math"]["f1"] == pytest.approx(1.0)


def test_eval_partial_agreement(tmp_path: Path) -> None:
    """One flipped label drops agreement and records a mismatch."""
    model_path, _ = _train_fixture_model(tmp_path)
    flipped = [
        (prompt, (["system"] if cats == ["math"] else cats))
        for prompt, cats in TINY_FIXTURE
    ]
    labels_path = _write_labels(tmp_path / "flipped.jsonl", flipped)
    report = eval_mod.evaluate(model_path, labels_path)
    # Both math rows now disagree (model still predicts math).
    assert report["n_total"] == len(TINY_FIXTURE)
    assert report["n_agree"] == len(TINY_FIXTURE) - 2
    assert report["agreement"] == pytest.approx(
        (len(TINY_FIXTURE) - 2) / len(TINY_FIXTURE)
    )
    assert len(report["mismatches"]) == 2
    assert report["mismatches"][0]["expected"] == ["system"]
