"""Resource and accuracy probes for routing-classifier evals.

Pure measurement helpers shared by the eval harness: GPU/CPU
footprints, the shared-box latency gate, prediction scoring,
and JSON report writing.  No model code lives here — callers
pass plain callables plus already-collected predictions.
"""

from __future__ import annotations

import json
import statistics
import subprocess
import time
from typing import Any, Callable, Optional, Sequence

#: Latency is measured only when the 1-minute load average is
#: below this.  The eval box is shared, so timings taken under
#: heavy load would not represent either candidate fairly.
LATENCY_MAX_LOAD = 4.0

#: Repeats per prompt for the latency probe.
LATENCY_REPEATS = 5


def read_vram_mib() -> Optional[float]:
    """Return used GPU memory in MiB, or None when unreadable."""
    try:
        out = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=memory.used",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    try:
        return float(out.stdout.strip().splitlines()[0])
    except (IndexError, ValueError):
        return None


def read_rss_mib() -> Optional[float]:
    """Return this process's resident memory in MiB, or None."""
    try:
        import resource

        kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    except (ImportError, OSError):
        return None
    # Linux reports ru_maxrss in KiB; macOS in bytes.
    if kb > 10**9:
        return kb / 1024.0 / 1024.0
    return kb / 1024.0


def read_loadavg_1m() -> Optional[float]:
    """Return the 1-minute load average, or None when unreadable."""
    try:
        with open("/proc/loadavg", encoding="utf-8") as handle:
            return float(handle.read().split()[0])
    except (OSError, ValueError, IndexError):
        return None


def latency_allowed(load: Optional[float]) -> bool:
    """Return True when timings may be measured at *load*."""
    return load is not None and load < LATENCY_MAX_LOAD


def score_predictions(
    pairs: Sequence[tuple[Sequence[str], Sequence[str]]],
    max_mismatches: int = 10,
) -> dict[str, Any]:
    """Score (expected, predicted) pairs; exact-set agreement."""
    n_agree = 0
    mismatches: list[dict[str, Any]] = []
    counts: dict[str, dict[str, int]] = {}
    for expected, predicted in pairs:
        exp_set = set(expected)
        pred_set = set(predicted)
        if exp_set == pred_set:
            n_agree += 1
        elif len(mismatches) < max_mismatches:
            mismatches.append(
                {
                    "expected": sorted(exp_set),
                    "predicted": sorted(pred_set),
                }
            )
        for label in exp_set | pred_set:
            slot = counts.setdefault(
                label, {"agreed": 0, "predicted": 0, "expected": 0}
            )
            slot["predicted"] += label in pred_set
            slot["expected"] += label in exp_set
            slot["agreed"] += label in (exp_set & pred_set)
    total = len(pairs)
    return {
        "n_total": total,
        "n_agree": n_agree,
        "agreement": (n_agree / total) if total else 0.0,
        "per_label": _per_label_f1(counts),
        "mismatches": mismatches,
    }


def measure_latency_ms(
    predict_one: Callable[[str], list[str]],
    prompts: Sequence[str],
    repeats: int = LATENCY_REPEATS,
) -> dict[str, Any]:
    """Time single-prompt predictions; all figures in milliseconds."""
    samples: list[float] = []
    for prompt in prompts:
        predict_one(prompt)
        for _ in range(repeats):
            start = time.perf_counter()
            predict_one(prompt)
            samples.append((time.perf_counter() - start) * 1000.0)
    samples.sort()
    return {
        "n_prompts": len(prompts),
        "repeats": repeats,
        "mean_ms": round(statistics.fmean(samples), 3),
        "p50_ms": round(_percentile(samples, 50), 3),
        "p95_ms": round(_percentile(samples, 95), 3),
    }


def write_report(path: str, report: dict[str, Any]) -> str:
    """Write *report* as JSON to *path*; return *path*."""
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, sort_keys=True)
        handle.write("\n")
    return path


def _per_label_f1(
    counts: dict[str, dict[str, int]],
) -> dict[str, dict[str, float]]:
    """Return precision/recall/F1 per label from raw counts."""
    scored: dict[str, dict[str, float]] = {}
    for label in sorted(counts):
        slot = counts[label]
        agreed = slot["agreed"]
        predicted = slot["predicted"]
        expected = slot["expected"]
        precision = agreed / predicted if predicted else 0.0
        recall = agreed / expected if expected else 0.0
        if precision + recall:
            f1 = 2 * precision * recall / (precision + recall)
        else:
            f1 = 0.0
        scored[label] = {
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
        }
    return scored


def _percentile(sorted_vals: Sequence[float], pct: float) -> float:
    """Return the *pct* percentile of ascending *sorted_vals*."""
    if not sorted_vals:
        return 0.0
    rank = (len(sorted_vals) - 1) * pct / 100.0
    low = int(rank)
    high = min(low + 1, len(sorted_vals) - 1)
    frac = rank - low
    return sorted_vals[low] * (1.0 - frac) + sorted_vals[high] * frac
