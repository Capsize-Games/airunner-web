#!/usr/bin/env python3
"""Layering checks that keep the engine free of product code.

The engine (``server/src/airunner_engine`` and ``client/src``) must not
know that UwUchat exists. Today it does, in two ways: direct imports of
``projects.uwuchat.server.*`` and product naming scattered through engine
modules. See ``plans/repo-separation.md`` findings F2 and F3.

This is a *ratchet*, not a gate. Every violation present when the check was
introduced is recorded in ``scripts/layering_allowlist.txt``. The check
fails only on violations that are not on that list, so the count can go
down but never up. Run with ``--prune`` to drop entries that have been
fixed, and with ``--baseline`` to regenerate the list from scratch.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
ALLOWLIST = REPO_ROOT / "scripts" / "layering_allowlist.txt"
SKIP_PARTS = frozenset({"__pycache__", "node_modules", "dist", ".git"})

# Paths that will never leave the ratchet and must not go into
# layering_allowlist.txt, because --prune/--baseline regenerate that
# file wholesale and would silently drop any comment placed next to
# an entry there. A permanent exception belongs here instead, with
# its reason inline, so nobody "fixes" it later by editing the
# generated file. Applied migrations are immutable history —
# CLAUDE.md is explicit that a mistake gets a follow-up revision, not
# an edit — so a migration's own docstring naming a product is
# permanent, not a violation to work down (plan phase 1, issue #252).
PERMANENT_EXCEPTIONS: dict[str, str] = {
    "server/src/airunner_engine/database/alembic/versions/"
    "f2b3c13e6a1n_replace_email_thread_summaries_with_body_chunks.py": (
        "Applied migration; its docstring names the product it was "
        "written for. Migrations are immutable history — edit a "
        "follow-up revision instead, never this file."
    ),
    "server/src/airunner_engine/database/alembic/versions/"
    "f83d163b1dc9_add_discord_gateway_tables.py": (
        "Same rule: an applied migration's docstring naming the "
        "product it was written for is not edited after the fact."
    ),
    "server/src/airunner_engine/database/alembic/versions/"
    "07bdf7773f84_add_code_credits_balance_to_accounts.py": (
        "Same rule: an applied migration's docstring names the "
        "product its code-credits feature was written for."
    ),
    "server/src/airunner_engine/database/alembic/versions/"
    "be9c1a2d3e65_add_uwu_conversations.py": (
        "Same rule: an applied migration whose table/index names "
        "(uwu_conversations) are the product's own naming, baked "
        "into raw SQL DDL — a rename would need a follow-up "
        "revision, not an edit here, and this table has no live "
        "callers to justify one (plan phase 2, issue #255)."
    ),
    "server/src/airunner_engine/database/models/"
    "bot_direct_message_thread.py": (
        "The model class was renamed off the product's naming; its "
        "``__tablename__`` was deliberately left as the physical "
        "table name (uwu_conversations) since changing it needs a "
        "migration this unused table does not justify (plan phase "
        "2, issue #255)."
    ),
    "server/src/airunner_engine/database/alembic/versions/"
    "be9c1a2d3e74_add_posts.py": (
        "Same rule: an applied migration's docstring names the "
        "product its posts feature was written for."
    ),
    "server/src/airunner_engine/database/alembic/versions/"
    "be9c1a2d3e84_add_gems_to_users.py": (
        "Same rule: the revision is stubbed to a no-op because the "
        "gem economy moved to the product that owns it, and the "
        "docstring has to name that product to explain why the "
        "column is no longer created. The revision itself cannot be "
        "deleted — every existing tenant schema records it."
    ),
    "server/src/airunner_engine/database/alembic/versions/"
    "f83d163b1dca_add_uwuchat_portable_identity.py": (
        "Same rule: an applied migration whose docstring and DDL "
        "create the product's own tables "
        "(uwuchat_portable_identities, "
        "uwuchat_portable_conversations). A rename would need a "
        "follow-up revision, not an edit here (plan phase 2)."
    ),
    "server/src/airunner_engine/database/alembic/versions/"
    "f83d163b1dcb_retarget_portable_mapping_foreign_keys.py": (
        "Same rule: an applied migration altering the same "
        "product-owned tables — the baked-in table names cannot be "
        "edited after the fact (plan phase 2)."
    ),
    "server/src/airunner_engine/database/alembic/versions/"
    "c0f284099bdf_add_capsize_account_and_companion_.py": (
        "Same rule: an applied migration whose table and "
        "constraint names (uwuchat_capsize_account_identities, "
        "uwuchat_companion_persona_links) are the product's own "
        "naming, baked into DDL (plan phase 2)."
    ),
}


@dataclass(frozen=True)
class Rule:
    """One layering rule: a pattern that must not appear under a root."""

    name: str
    root: str
    suffixes: tuple[str, ...]
    pattern: str
    reason: str


RULES: tuple[Rule, ...] = (
    Rule(
        name="engine-references-product",
        root="server/src/airunner_engine",
        suffixes=(".py",),
        # Both forms count: a static ``from projects.uwuchat...`` import and
        # the dotted path passed to importlib as a string, which is how most
        # of these call sites are actually written.
        pattern=r"projects[./]uwuchat|(?:from|import)\s+projects[.\s]",
        reason=(
            "The engine must not reference a product, statically or by "
            "module path. Invert the dependency with an extension hook "
            "(plan phase 1)."
        ),
    ),
    Rule(
        name="engine-mentions-product",
        root="server/src/airunner_engine",
        suffixes=(".py",),
        pattern=r"(?i)uwu",
        reason=(
            "Product naming in engine code. Rename the engine concept or "
            "move the code to the product (plan phase 2)."
        ),
    ),
    Rule(
        name="client-mentions-product",
        root="client/src",
        suffixes=(".ts", ".tsx", ".css", ".scss"),
        pattern=r"(?i)uwu",
        reason=(
            "Product naming in the engine client. Move it to the product "
            "overlay (plan phase 2)."
        ),
    ),
)


def iter_files(rule: Rule) -> list[Path]:
    """Return every file under ``rule.root`` that the rule applies to."""
    root = REPO_ROOT / rule.root
    if not root.is_dir():
        return []
    found = [
        path
        for path in sorted(root.rglob("*"))
        if path.suffix in rule.suffixes
        and path.is_file()
        and SKIP_PARTS.isdisjoint(path.parts)
    ]
    return found


def violations_for(rule: Rule) -> set[str]:
    """Return repo-relative paths under ``rule`` that match its pattern.

    A path in ``PERMANENT_EXCEPTIONS`` is never reported, in either
    direction: it does not count as a violation to fix, and it is
    never written to the allowlist for --prune/--baseline to
    (re)discover.
    """
    regex = re.compile(rule.pattern)
    hits: set[str] = set()
    for path in iter_files(rule):
        rel = path.relative_to(REPO_ROOT).as_posix()
        if rel in PERMANENT_EXCEPTIONS:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if regex.search(text):
            hits.add(rel)
    return hits


def scan() -> dict[str, set[str]]:
    """Return current violations keyed by rule name."""
    return {rule.name: violations_for(rule) for rule in RULES}


def load_allowlist() -> dict[str, set[str]]:
    """Read the recorded violations, keyed by rule name."""
    allowed: dict[str, set[str]] = {rule.name: set() for rule in RULES}
    if not ALLOWLIST.exists():
        return allowed
    for line in ALLOWLIST.read_text(encoding="utf-8").splitlines():
        entry = line.strip()
        if not entry or entry.startswith("#"):
            continue
        rule_name, _, path = entry.partition("::")
        if rule_name in allowed and path:
            allowed[rule_name].add(path)
    return allowed


def write_allowlist(current: dict[str, set[str]]) -> None:
    """Persist ``current`` as the new recorded baseline."""
    lines = [
        "# Recorded layering violations — see plans/repo-separation.md.",
        "# This list may shrink. It must never grow.",
        "# Regenerate: python3 scripts/check_layering.py --baseline",
        "",
    ]
    for rule in RULES:
        paths = sorted(current.get(rule.name, set()))
        lines.append(f"# {rule.name}: {len(paths)}")
        lines.extend(f"{rule.name}::{path}" for path in paths)
        lines.append("")
    ALLOWLIST.write_text("\n".join(lines), encoding="utf-8")


def report(current: dict[str, set[str]], allowed: dict[str, set[str]]) -> int:
    """Print the ratchet status and return the intended exit code."""
    failed = False
    for rule in RULES:
        now = current[rule.name]
        was = allowed[rule.name]
        print(f"{rule.name}: {len(now)} (recorded {len(was)})")
        failed |= _report_new(rule, sorted(now - was))
        _report_fixed(sorted(was - now))
    if PERMANENT_EXCEPTIONS:
        print(f"permanent exceptions ({len(PERMANENT_EXCEPTIONS)}):")
        for path, reason in sorted(PERMANENT_EXCEPTIONS.items()):
            print(f"    {path}: {reason}")
    return 1 if failed else 0


def _report_new(rule: Rule, new: list[str]) -> bool:
    """Print violations that are not on the allowlist. True if any."""
    if not new:
        return False
    print(f"  NEW violations ({len(new)}) — {rule.reason}")
    for path in new:
        print(f"    {path}")
    return True


def _report_fixed(fixed: list[str]) -> None:
    """Print allowlisted entries that no longer violate."""
    if not fixed:
        return
    print(f"  fixed, prunable ({len(fixed)}):")
    for path in fixed:
        print(f"    {path}")


def main() -> int:
    """Entry point. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--baseline",
        action="store_true",
        help="Record all current violations as the new baseline.",
    )
    parser.add_argument(
        "--prune",
        action="store_true",
        help="Drop allowlist entries that no longer violate.",
    )
    args = parser.parse_args()
    current = scan()
    if args.baseline:
        write_allowlist(current)
        print(f"Baseline written to {ALLOWLIST.relative_to(REPO_ROOT)}")
        return 0
    allowed = load_allowlist()
    if args.prune:
        write_allowlist({k: current[k] & allowed[k] for k in current})
        print(f"Pruned {ALLOWLIST.relative_to(REPO_ROOT)}")
        return 0
    return report(current, allowed)


if __name__ == "__main__":
    sys.exit(main())
