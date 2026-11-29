"""Mine classifier seed labels from classification unit tests.

Each entry below was read out of an existing unit test; the miner
verifies every prompt string still appears verbatim (modulo
whitespace) in its source test file, then writes one labeled
JSONL record per entry.  Records share the decision-log shape
(``prompt`` / ``final_categories`` / ``selected_tools``) so the
one shared loader reads seed and production logs alike::

    python server/scripts/mine_classifier_seed.py
    python server/scripts/mine_classifier_seed.py --check
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Sequence

SEED_ENTRIES: tuple[tuple[str, tuple[str, ...], str, str], ...] = (
    # (prompt, final_categories, source_test, selected_tools_csv)
    ("remind me that i need to start promoting the site this friday",
     ("system",), "triggers", ""),
    ("schedule a dentist appointment for next Tuesday at 3pm",
     ("system",), "triggers", ""),
    ("set a reminder to call Mom on Sunday",
     ("system",), "triggers", ""),
    ("add to my calendar: team standup every Monday at 9am",
     ("system",), "triggers", ""),
    ("block off Tuesday afternoon for the redesign review",
     ("system",), "triggers", ""),
    ("remind me to call Mom on Sunday",
     ("system",), "triggers", ""),
    ("try again - we're trying to see tomorrow's weather",
     ("system",), "triggers", ""),
    ("try to find the 10 day forecast for me",
     ("system",), "triggers", ""),
    ("how hot is it going to be this weekend?",
     ("system",), "triggers", ""),
    ("how cold does it get in Denver in January?",
     ("system",), "triggers", ""),
    ("is it raining outside?",
     ("system",), "triggers", ""),
    ("is it going to snow tomorrow?",
     ("system",), "triggers", ""),
    ("what's the weather in Reykjavik right now?",
     ("system",), "triggers", ""),
    ("what's the weather like in Chicago?",
     ("system",), "triggers", ""),
    ("what's the weather like?",
     ("system",), "triggers", ""),
    ("find the weather for my location",
     ("system",), "triggers", ""),
    ("what did we talk about yesterday?",
     ("recall",), "triggers", ""),
    ("do you remember when I mentioned my trip?",
     ("recall",), "triggers", ""),
    ("what do you know about Jon from my email?",
     ("recall",), "triggers", ""),
    ("check my inbox for anything about the job application",
     ("recall",), "triggers", ""),
    ("is there anything in my email about the US government job?",
     ("recall",), "triggers", ""),
    ("can you see information about the us gov job position i "
     "applied for recently in my email?",
     ("recall",), "triggers", ""),
    ("can you calculate the square root of 144?",
     ("math",), "triggers", ""),
    ("solve for x in this equation",
     ("math",), "triggers", ""),
    ("what percent of 80 is 20?",
     ("math",), "triggers", ""),
    ("A farmer has 17 sheep. All but 9 die. Then he buys twice "
     "as many as he has left. How many sheep does he have now?",
     ("math",), "triggers", ""),
    ("search for the latest news about AI",
     ("research",), "triggers", ""),
    ("what's the most recent news on this?",
     ("research",), "triggers", ""),
    ("hello, how are you today?",
     (), "triggers", ""),
    ("hello, how are you?",
     (), "triggers", ""),
    ("I turned 30 this year",
     (), "triggers", ""),
    ("email me the recipe when you get a chance",
     (), "triggers", ""),
    ("what is the weather",
     ("system",), "complexity_gate", "get_my_weather"),
    ("hello",
     (), "complexity_gate", ""),
)

SOURCE_FILES = {
    "triggers": os.path.join(
        "server", "tests", "test_tool_classification_triggers.py"
    ),
    "complexity_gate": os.path.join(
        "server", "src", "airunner_engine", "tests", "unit",
        "test_complexity_gate.py",
    ),
}

AVAILABLE_CATEGORIES = [
    "research", "math", "image", "system", "recall",
    "knowledge", "code",
]


def _collapse(text: str) -> str:
    """Collapse whitespace and drop double quotes.

    Dropping quotes lets prompts written as adjacent literals
    ("... " "...") match their concatenated runtime form.
    """
    return " ".join(text.replace('"', " ").split())


def _repo_root() -> str:
    """Return the repo root (parent of this script's server dir)."""
    here = os.path.abspath(__file__)
    server_dir = os.path.dirname(os.path.dirname(here))
    return os.path.dirname(server_dir)


def default_output_path() -> str:
    """Return the checked-in seed JSONL path in the package."""
    return os.path.join(
        _repo_root(), "server", "src", "airunner_engine", "llm",
        "managers", "mixins", "fast_tool_classifier", "data",
        "seed.jsonl",
    )


def verify_provenance() -> list[str]:
    """Return one error per prompt missing from its source file."""
    root = _repo_root()
    texts: dict[str, str] = {}
    for key, rel in SOURCE_FILES.items():
        with open(os.path.join(root, rel), encoding="utf-8") as handle:
            texts[key] = _collapse(handle.read())
    errors: list[str] = []
    for prompt, _cats, source, _tools in SEED_ENTRIES:
        if _collapse(prompt) not in texts[source]:
            errors.append(f"missing from {source}: {prompt!r}")
    return errors


def write_seed(path: str) -> int:
    """Verify provenance, write seed JSONL, return entry count."""
    errors = verify_provenance()
    if errors:
        raise SystemExit("seed provenance failed:\n" + "\n".join(errors))
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        for prompt, categories, source, tools_csv in SEED_ENTRIES:
            record = {
                "prompt": prompt,
                "available_categories": AVAILABLE_CATEGORIES,
                "final_categories": list(categories),
                "selected_tools": (
                    tools_csv.split(",") if tools_csv else []
                ),
                "source": source,
            }
            handle.write(json.dumps(record) + "\n")
    return len(SEED_ENTRIES)


def build_parser() -> argparse.ArgumentParser:
    """Return the miner-script argument parser."""
    parser = argparse.ArgumentParser(
        description="Mine classifier seed labels from unit tests.",
    )
    parser.add_argument(
        "-o", "--output", default=None,
        help="seed JSONL path (default: package data/seed.jsonl)",
    )
    parser.add_argument(
        "--check", action="store_true",
        help="verify provenance without writing",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point; returns a process exit code."""
    args = build_parser().parse_args(argv)
    if args.check:
        errors = verify_provenance()
        if errors:
            print("\n".join(errors))
            return 1
        print(f"provenance ok: {len(SEED_ENTRIES)} entries")
        return 0
    output = args.output or default_output_path()
    count = write_seed(output)
    print(f"wrote {count} seed records to {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
