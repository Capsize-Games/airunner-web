"""Version helpers for AIRunner service code."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as package_version
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

PACKAGE_NAMES = (
    "airunner",
    "airunner-engine",
    # Old distribution name (issue #258); kept as a fallback for
    # environments with a pre-rename install.
    "airunner-services",
)


def _checkout_metadata_path(candidate: Path) -> Path | None:
    """Return the package-metadata module under *candidate*, if any.

    Since #258 the engine is pip-installable from ``server/``, so the
    walk-up usually stops there; older checkouts stop at the repo
    root with the metadata one level down.
    """
    direct = candidate / "package_metadata.py"
    if direct.is_file():
        return direct
    nested = candidate / "server" / "package_metadata.py"
    if nested.is_file():
        return nested
    return None


def _load_checkout_version() -> str:
    """Return the repo version when running directly from a checkout."""
    current = Path(__file__).resolve()
    for candidate in current.parents:
        if not (candidate / "pyproject.toml").exists():
            continue
        module_path = _checkout_metadata_path(candidate)
        if module_path is None:
            continue
        spec = spec_from_file_location(
            "airunner_services_package_metadata",
            module_path,
        )
        if spec is None or spec.loader is None:
            continue
        module = module_from_spec(spec)
        spec.loader.exec_module(module)
        return getattr(module, "VERSION", "")
    return ""


def get_version() -> str:
    """Return the current AIRunner version from installed metadata or checkout."""
    for package_name in PACKAGE_NAMES:
        try:
            return package_version(package_name)
        except PackageNotFoundError:
            continue
        except Exception:
            continue
    return _load_checkout_version()
