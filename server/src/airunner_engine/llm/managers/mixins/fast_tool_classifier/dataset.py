"""Shared loader for classifier training labels.

One loader reads both the checked-in seed JSONL (mined from unit
tests) and production LLM-decision JSONL emitted by
``tool_classification_mixin.decision_log``::

    {timestamp, prompt, available_categories, raw_output,
     final_categories, selected_tools}

Seed records carry the same ``prompt`` / ``final_categories`` /
``selected_tools`` fields (plus a ``source`` provenance note) and
omit ``timestamp`` / ``raw_output``; all optional fields are
tolerated here.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Iterable, Sequence

#: Categories the LLM classifier may emit (mirrors the classify
#: path's ``available_categories``; ``"none"`` means "no tools").
AVAILABLE_CATEGORIES = (
    "research",
    "math",
    "image",
    "system",
    "recall",
    "knowledge",
    "code",
)


@dataclass(frozen=True)
class LabeledExample:
    """One prompt with its expected routing outcome."""

    prompt: str
    categories: tuple[str, ...]
    tools: tuple[str, ...] = ()


def _normalize_categories(raw: Any) -> tuple[str, ...]:
    """Lowercase, strip, drop "none"/blanks, dedupe in order."""
    if not isinstance(raw, (list, tuple)):
        return ()
    cleaned: list[str] = []
    for item in raw:
        if not isinstance(item, str):
            continue
        name = item.strip().lower()
        if not name or name == "none":
            continue
        if name not in cleaned:
            cleaned.append(name)
    return tuple(cleaned)


def _normalize_tools(raw: Any) -> tuple[str, ...]:
    """Strip and dedupe tool names, tolerating missing values."""
    if not isinstance(raw, (list, tuple)):
        return ()
    cleaned: list[str] = []
    for item in raw:
        if not isinstance(item, str):
            continue
        name = item.strip()
        if name and name not in cleaned:
            cleaned.append(name)
    return tuple(cleaned)


def parse_record(record: Any) -> LabeledExample | None:
    """Convert one decoded JSON value; None when unusable."""
    if not isinstance(record, dict):
        return None
    prompt = record.get("prompt", "")
    if not isinstance(prompt, str) or not prompt.strip():
        return None
    return LabeledExample(
        prompt=prompt,
        categories=_normalize_categories(
            record.get("final_categories", [])
        ),
        tools=_normalize_tools(record.get("selected_tools", [])),
    )


def load_labeled_jsonl(paths: Sequence[str]) -> list[LabeledExample]:
    """Load labeled examples from one or more JSONL files.

    Blank lines and malformed/unusable records are skipped so a
    single corrupt decision-log line never breaks training.
    """
    examples: list[LabeledExample] = []
    for path in paths:
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                if not line.strip():
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    continue
                example = parse_record(record)
                if example is not None:
                    examples.append(example)
    return examples


def labels_in(examples: Iterable[LabeledExample]) -> list[str]:
    """Return sorted distinct categories observed in *examples*."""
    seen: set[str] = set()
    for example in examples:
        seen.update(example.categories)
    return sorted(seen)
