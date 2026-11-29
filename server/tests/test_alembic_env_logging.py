"""Alembic env must not silence the host application's loggers.

Migrations run inside request/WS handling (``_ensure_tenant_ready``).
``logging.config.fileConfig`` defaults ``disable_existing_loggers``
to True, which killed every app warning — including the bootstrap
and RPC warnings that report migration failures themselves.
"""

from __future__ import annotations

from pathlib import Path


def test_env_keeps_existing_loggers_enabled() -> None:
    """``env.py`` passes ``disable_existing_loggers=False``."""
    # Read the file instead of importing it: env.py executes
    # migration-context code at import time (alembic.context).
    here = Path(__file__).resolve()
    env_py = (
        here.parents[1]
        / "src"
        / "airunner_engine"
        / "database"
        / "alembic"
        / "env.py"
    )
    assert "disable_existing_loggers=False" in env_py.read_text()
