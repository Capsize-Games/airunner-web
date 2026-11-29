"""Core migration graph must load without extension revisions.

Regression for BUG 8e84a714: core c0f284099bdf depended_on auth
06897b66af99, so a bare core-only ScriptDirectory raised KeyError
before any test logic. Core must not carry cross-tree edges.
"""

from __future__ import annotations

from pathlib import Path


def _depends_line() -> str:
    path = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "airunner_engine"
        / "database"
        / "alembic"
        / "versions"
        / "c0f284099bdf_add_capsize_account_and_companion_.py"
    )
    for line in path.read_text().splitlines():
        if line.startswith("depends_on"):
            return line.strip()
    return ""


def test_core_migration_has_no_extension_edge() -> None:
    line = _depends_line()
    assert "06897b66af99" not in line
    assert line == "depends_on: str | Sequence[str] | None = None"
