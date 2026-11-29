"""Route registration helper extracted from server_helpers.py."""

from __future__ import annotations

import importlib
from pathlib import Path

from fastapi import FastAPI

from airunner_engine.api.server_routes_specs import _ROUTE_SPECS
from airunner_engine.extensions import route_contributions


def _ensure_repo_root_on_path() -> None:
    """Add the repository root to ``sys.path``.

    Extensions that ship inside this repository rather than as installed
    distributions (everything under ``extensions/`` and ``projects/``)
    are only importable once the repository root is on the path. This
    goes away for any extension that becomes a real package — see
    ``plans/repo-separation.md``.

    Idempotent: safe to call from any startup path.
    """
    import sys

    # api/ → airunner_engine/ → src/ → server/ → <repo root>
    here = Path(__file__).resolve().parent
    repo_root = str(here.parent.parent.parent.parent)
    if repo_root not in sys.path:
        sys.path.insert(0, repo_root)


def _safe_import_router(module_name: str, attr: str = "router"):
    """Import one router module, returning None on ImportError."""
    try:
        mod = importlib.import_module(module_name)
        return getattr(mod, attr)
    except ImportError:
        # Retry after ensuring the repo root is on sys.path
        _ensure_repo_root_on_path()
        try:
            mod = importlib.import_module(module_name)
            return getattr(mod, attr)
        except ImportError:
            return None


def _all_route_specs() -> list[tuple]:
    """Return engine route specs followed by extension-contributed ones.

    Engine first preserves the previous registration order, which
    matters where two routers claim overlapping prefixes: FastAPI
    serves the first match.
    """
    _ensure_repo_root_on_path()
    return list(_ROUTE_SPECS) + route_contributions.route_specs()


def register_routes(app: FastAPI) -> None:
    """Register all API route handlers."""
    for spec in _all_route_specs():
        module_name = spec[1]
        include_kwargs = spec[2]
        attr = spec[4] if len(spec) > 4 else "router"
        router = _safe_import_router(module_name, attr)
        if router is not None:
            app.include_router(router, **include_kwargs)
    route_contributions.register_route_guards()
