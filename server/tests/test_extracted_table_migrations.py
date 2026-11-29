"""Migrations must not assume an extracted table still exists.

Several features were extracted from this repository and their CREATE
migrations left behind as no-op stubs — rooms and world_events are
owned elsewhere now.  The stubs were added, but the *later* migrations
that ALTER those tables were not guarded, and they probe columns with
``inspect(conn).get_columns(table)``, which raises ``NoSuchTableError``
when the table is absent rather than reporting "no such column".

That aborted the whole upgrade, so a database built from the current
models could not migrate at all: a fresh install stopped at
be9c1a2d3e73 with ``NoSuchTableError: rooms``.

These are static checks so they run without a database.  The end-to-end
proof is running the upgrade against an empty database, which belongs
to the migration-idempotency suite and needs PostgreSQL.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

_VERSIONS = (
    Path(__file__).resolve().parents[1]
    / "src/airunner_engine/database/alembic/versions"
)

#: Tables whose CREATE migration is now a no-op stub, so they exist
#: only where the owning extension is installed.
_EXTRACTED = ("rooms", "room_memberships", "room_messages",
              "world_events")


def _migrations_touching(table: str) -> list[Path]:
    """Return migrations that name *table* outside of a stub no-op."""
    found = []
    for path in sorted(_VERSIONS.glob("*.py")):
        text = path.read_text()
        if f'"{table}"' not in text and f"'{table}'" not in text:
            continue
        if "get_columns" not in text and "ALTER TABLE" not in text:
            continue
        found.append(path)
    return found


def _defines_table_guard(path: Path) -> bool:
    """Return whether the module defines a table-existence helper."""
    tree = ast.parse(path.read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            if node.name == "_table_exists":
                return True
    return "has_table" in path.read_text()


@pytest.mark.parametrize("table", _EXTRACTED)
def test_extracted_tables_are_guarded(table: str) -> None:
    """Every migration altering an extracted table checks it exists.

    Without the guard the upgrade raises NoSuchTableError and stops,
    which is why a fresh install could not be migrated.
    """
    unguarded = [
        p.name
        for p in _migrations_touching(table)
        if not _defines_table_guard(p)
    ]
    assert not unguarded, (
        f"migrations touching extracted table {table!r} without an "
        f"existence guard: {unguarded}"
    )


def test_guard_uses_has_table_not_column_probe() -> None:
    """The guard must not itself probe columns.

    ``get_columns`` is what raises on a missing table, so a guard
    written with it would reintroduce the original failure.
    """
    for table in _EXTRACTED:
        for path in _migrations_touching(table):
            text = path.read_text()
            if "_table_exists" not in text:
                continue
            body = text.split("def _table_exists", 1)[1]
            body = body.split("\ndef ", 1)[0]
            assert "get_columns" not in body, (
                f"{path.name}: _table_exists must use has_table"
            )
