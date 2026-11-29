"""Shared Alembic migration loader for tests.

Builds a ``ScriptDirectory`` over the core versions directory plus
every loaded extension's versions directory — the same revision map
the production path (``setup_database``) builds. A bare core-only
``ScriptDirectory`` cannot resolve cross-tree edges such as core
``c0f284099bdf``'s ``depends_on`` on auth ``06897b66af99`` and fails
with ``KeyError`` before any test logic runs.
"""

from __future__ import annotations

import importlib
import os
from pathlib import Path
from types import ModuleType

from alembic.config import Config
from alembic.script import ScriptDirectory

from airunner_engine.database.setup_migrations import (
    _append_extension_migration_paths,
)
from airunner_engine.database.setup_shared import _version_locations
from airunner_engine.extensions.loader import load_extensions


def _script_directory() -> ScriptDirectory:
    """Build the core+extensions revision map (no DB touch)."""
    load_extensions()
    setup_db_module = importlib.import_module(
        "airunner_engine.database.setup_database"
    )
    alembic_dir = (
        Path(setup_db_module.__file__).resolve().parent / "alembic"
    )
    locations = _version_locations(alembic_dir.parent, alembic_dir)
    _append_extension_migration_paths(locations)
    cfg = Config()
    cfg.set_main_option("script_location", str(alembic_dir))
    # Production gets this from alembic.ini; the joined locations
    # only split correctly when the separator is declared.
    cfg.set_main_option("version_path_separator", "os")
    cfg.set_main_option(
        "version_locations",
        os.pathsep.join(str(p) for p in locations),
    )
    return ScriptDirectory.from_config(cfg)


def load_migration_module(revision: str) -> ModuleType:
    """Load one migration module by revision id."""
    return _script_directory().get_revision(revision).module
