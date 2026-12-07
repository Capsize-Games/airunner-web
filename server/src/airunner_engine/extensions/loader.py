"""Extension discovery and hook application.

The loader reads the ``EXTENSIONS`` setting to discover enabled
extensions, imports their ``ExtensionConfig`` subclass, and applies
server-side hooks (routes, middleware, models, migrations) to the
FastAPI application and database setup.
"""

from __future__ import annotations

import importlib
import logging
import os
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI

from airunner_engine.conf import settings
from airunner_engine.extensions.config import ExtensionConfig

logger = logging.getLogger(__name__)

_loaded_extensions: dict[str, ExtensionConfig] = {}
_loader_instance: Optional["ExtensionLoader"] = None


def _is_project_deployment() -> bool:
    """Return True when AIRUNNER_PROJECT is configured via env or settings."""
    env_proj = (os.environ.get("AIRUNNER_PROJECT", "") or "").strip()
    if env_proj:
        return True
    try:
        cfg_proj = str(getattr(settings, "AIRUNNER_PROJECT", "") or "").strip()
    except Exception:
        cfg_proj = ""
    return bool(cfg_proj)


class ExtensionLoader:
    """Discovers, loads, and applies configured extensions."""

    def __init__(self) -> None:
        self.configs: dict[str, ExtensionConfig] = {}

    # ------------------------------------------------------------------
    # Discovery
    # ------------------------------------------------------------------
    def load(self) -> dict[str, ExtensionConfig]:
        """Import all configured extensions and return their configs."""
        project_mode = _is_project_deployment()
        for path in settings.EXTENSIONS:
            if not path:
                continue
            path_str = str(path)
            is_auth_ext = "auth" in path_str
            try:
                mod = importlib.import_module(path_str)
                config = self._extract_config(mod)
                if config is not None:
                    self.configs[config.name] = config
            except ModuleNotFoundError as exc:
                if project_mode or is_auth_ext:
                    raise RuntimeError(
                        f"Failed to import required extension '{path_str}'"
                    ) from exc
                logger.warning(
                    "Optional extension '%s' not found; skipping", path_str
                )
            except Exception as exc:
                if project_mode or is_auth_ext:
                    raise RuntimeError(
                        f"Failed to load extension '{path_str}'"
                    ) from exc
                logger.warning(
                    "Optional extension '%s' failed to load: %s",
                    path_str,
                    exc,
                )
        return self.configs

    @staticmethod
    def _extract_config(module: Any) -> Optional[ExtensionConfig]:
        """Find the ``ExtensionConfig`` subclass in one module."""
        project_mode = _is_project_deployment()
        mod_name = getattr(module, "__name__", "")
        for attr_name in dir(module):
            attr = getattr(module, attr_name, None)
            if (
                isinstance(attr, type)
                and issubclass(attr, ExtensionConfig)
                and attr is not ExtensionConfig
            ):
                is_auth_cfg = (
                    getattr(attr, "name", "") == "auth"
                    or "auth" in mod_name
                )
                try:
                    return attr()
                except Exception as exc:
                    if project_mode or is_auth_cfg:
                        raise RuntimeError(
                            f"Failed to instantiate extension config "
                            f"'{attr.__name__}' from '{mod_name}'"
                        ) from exc
                    logger.warning(
                        "Failed to instantiate ExtensionConfig '%s': %s",
                        attr.__name__,
                        exc,
                    )
        return None

    # ------------------------------------------------------------------
    # Server-side hook application
    # ------------------------------------------------------------------
    def apply_server_hooks(self, app: FastAPI) -> None:
        """Register all extension hooks on a FastAPI application."""
        for config in self.configs.values():
            self._register_routes(app, config)
            self._register_middleware(app, config)
            self._call_ready(config)
        if _is_project_deployment() and not bool(
            getattr(getattr(app, "state", None), "project_auth_registered", False)
        ):
            raise RuntimeError(
                "AIRUNNER_PROJECT is set, but no project auth middleware "
                "registered (ensure 'extensions.auth.config' is enabled in "
                "EXTENSIONS and loads cleanly)."
            )

    @staticmethod
    def _register_routes(app: FastAPI, config: ExtensionConfig) -> None:
        """Auto-discover and register one extension's FastAPI router."""
        if not config.autodiscover_routes:
            return
        module_path = (
            config.server_routes_module or config.module_path("routes")
        )
        try:
            mod = importlib.import_module(module_path)
            router = getattr(mod, "router", None)
            if router is not None:
                prefix = f"/api/v1/{config.name}"
                tags = [config.label or config.name]
                app.include_router(router, prefix=prefix, tags=tags)
        except ModuleNotFoundError:
            pass  # Routes are optional

    @staticmethod
    def _register_middleware(app: FastAPI, config: ExtensionConfig) -> None:
        """Auto-discover and register one extension's middleware."""
        if not config.autodiscover_middleware:
            return
        module_path = (
            config.server_middleware_module
            or config.module_path("middleware")
        )
        is_auth = config.name == "auth"
        project_mode = _is_project_deployment()
        try:
            mod = importlib.import_module(module_path)
            register_fn = getattr(mod, "register", None)
            if register_fn is not None:
                register_fn(app)
            elif is_auth:
                raise RuntimeError(
                    f"Auth middleware module '{module_path}' does not "
                    "define register(app)"
                )
        except ModuleNotFoundError as exc:
            if is_auth or project_mode:
                raise RuntimeError(
                    f"Failed to import middleware module '{module_path}'"
                ) from exc
        except Exception as exc:
            if is_auth or project_mode:
                raise RuntimeError(
                    f"Failed to register middleware from '{module_path}'"
                ) from exc

    @staticmethod
    def _call_ready(config: ExtensionConfig) -> None:
        """Call the extension's ready() hook."""
        try:
            config.ready()
        except Exception:
            pass  # Never let an extension break startup

    # ------------------------------------------------------------------
    # Model / Migration discovery (used by setup_database)
    # ------------------------------------------------------------------
    def get_models(self) -> list[type]:
        """Return all SQLAlchemy models from loaded extensions."""
        models: list[type] = []
        for config in self.configs.values():
            if not config.autodiscover_models:
                continue
            module_path = (
                config.server_models_module
                or config.module_path("models")
            )
            try:
                mod = importlib.import_module(module_path)
                for attr_name in dir(mod):
                    attr = getattr(mod, attr_name, None)
                    if isinstance(attr, type) and hasattr(
                        attr, "__tablename__"
                    ):
                        models.append(attr)
            except ModuleNotFoundError:
                pass
        return models

    def get_migration_paths(self) -> list[Path]:
        """Return Alembic migration directories from loaded extensions.

        Each path points to a directory containing a ``versions/``
        subdirectory, suitable for appending to Alembic's
        ``version_locations``.

        The location is derived from each extension's *actually imported*
        package (``config.package``) rather than a guessed relative path,
        so it works no matter where the extension is installed relative
        to the engine package. Each product ships its own chain this way
        — see plans/repo-separation.md finding F10.
        """
        paths: list[Path] = []
        for config in self.configs.values():
            try:
                pkg = importlib.import_module(config.package)
            except ModuleNotFoundError:
                continue
            pkg_file = getattr(pkg, "__file__", None)
            if not pkg_file:
                continue
            candidate = (
                Path(pkg_file).resolve().parent / "server" / "migrations"
            )
            versions_dir = candidate / "versions"
            if versions_dir.is_dir():
                paths.append(candidate)
        return paths


# ------------------------------------------------------------------
# Module-level convenience API
# ------------------------------------------------------------------
def get_loader() -> ExtensionLoader:
    """Return the singleton extension loader (lazily initialised)."""
    global _loader_instance
    if _loader_instance is None:
        _loader_instance = ExtensionLoader()
    return _loader_instance


def load_extensions() -> dict[str, ExtensionConfig]:
    """Convenience: import all configured extensions."""
    loader = get_loader()
    return loader.load()


def apply_server_hooks(app: FastAPI) -> None:
    """Convenience: apply all extension hooks to a FastAPI app."""
    loader = get_loader()
    loader.apply_server_hooks(app)


def get_extension_models() -> list[type]:
    """Convenience: return all extension SQLAlchemy models."""
    return get_loader().get_models()


def get_extension_migration_paths() -> list[Path]:
    """Convenience: return all extension Alembic migration dirs."""
    return get_loader().get_migration_paths()


__all__ = [
    "ExtensionLoader",
    "get_loader",
    "load_extensions",
    "apply_server_hooks",
    "get_extension_models",
    "get_extension_migration_paths",
]
