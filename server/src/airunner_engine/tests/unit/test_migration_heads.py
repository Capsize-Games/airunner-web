"""Regression tests for the Alembic multi-head graph (issue #307).

Issue #307 reported ``RevisionError: ... overlaps with other
requested revisions ...`` when the auth lineage carried two heads.
The lineage is linear again; these tests lock that in without a
database by inspecting the revision graph on disk.
"""

from __future__ import annotations

import os
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory


def _auth_versions_dir() -> Path:
    """Return the auth extension's Alembic versions directory."""
    repo_root = Path(__file__).resolve().parents[5]
    return (
        repo_root / "extensions" / "auth" / "server"
        / "migrations" / "versions"
    )


def _script_directory() -> ScriptDirectory:
    """Return the production graph (engine + auth versions)."""
    engine_dir = Path(__file__).resolve().parents[2] / "database"
    engine_versions = engine_dir / "alembic" / "versions"
    assert engine_versions.is_dir()
    assert _auth_versions_dir().is_dir()
    cfg = Config(str(engine_dir / "alembic.ini"))
    cfg.set_main_option(
        "version_locations",
        os.pathsep.join(
            [str(engine_versions), str(_auth_versions_dir())]
        ),
    )
    return ScriptDirectory.from_config(cfg)


def test_heads_upgrade_target_resolves() -> None:
    """Resolving "heads" (what startup upgrades to) must not raise."""
    script = _script_directory()
    revisions = script.get_revisions("heads")
    assert len(revisions) >= 1


def test_auth_lineage_has_single_head() -> None:
    """The auth lineage must converge on exactly one head."""
    script = _script_directory()
    auth_dir = _auth_versions_dir()
    auth_ids = {
        rev.revision
        for rev in script.walk_revisions()
        if Path(rev.path).parent == auth_dir
    }
    assert len(auth_ids) > 1
    auth_heads = [
        head for head in script.get_heads() if head in auth_ids
    ]
    assert len(auth_heads) == 1
