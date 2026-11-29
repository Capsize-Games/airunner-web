"""Extension configuration — analogous to Django's AppConfig."""

from __future__ import annotations

from typing import Optional

from airunner_engine.extensions.hooks.celery import CeleryHooksMixin
from airunner_engine.extensions.hooks.lifecycle import (
    LifecycleHooksMixin,
)
from airunner_engine.extensions.hooks.pipeline import (
    PipelineHooksMixin,
)
from airunner_engine.extensions.hooks.routes import RouteHooksMixin
from airunner_engine.extensions.hooks.tools import ToolHooksMixin


class ExtensionConfig(
    CeleryHooksMixin,
    RouteHooksMixin,
    ToolHooksMixin,
    PipelineHooksMixin,
    LifecycleHooksMixin,
):
    """Base class for one extension's configuration.

    Subclasses define the extension's identity and optionally override
    the auto-discovered module paths. The hook groups (Celery, routes,
    tools, pipeline, lifecycle) each live in their own mixin under
    ``extensions/hooks/`` — see that package's docstring.

    Minimal example::

        class AuthExtension(ExtensionConfig):
            name = "auth"
            label = "Authentication"

    The framework then discovers:
    - ``extensions/auth/server/routes.py`` → FastAPI router
    - ``extensions/auth/server/models.py`` → SQLAlchemy models
    - ``extensions/auth/server/middleware.py`` → register(app) function
    - ``extensions/auth/server/migrations/`` → Alembic migrations
    - ``extensions/auth/client/routes.tsx`` → React route objects
    - ``extensions/auth/client/Provider.tsx`` → React provider component
    """

    name: str = ""
    label: str = ""
    description: str = ""

    # ---- Package location ----
    # The dotted package the extension's modules are discovered under.
    # Left unset it is derived from the config class's own module, so an
    # extension works wherever it is installed rather than only under
    # ``extensions/``. This is what lets a product ship as its own
    # distribution — see plans/repo-separation.md.
    package_name: Optional[str] = None

    # ---- Overridable module paths ----
    # By convention these are derived from `package`:
    #   {package}.server.routes
    #   {package}.server.models
    #   {package}.server.middleware
    server_routes_module: Optional[str] = None
    server_models_module: Optional[str] = None
    server_middleware_module: Optional[str] = None

    # ---- Convention-based discovery opt-outs ----
    # An extension whose routes or models are still wired up by older
    # code sets these False so the loader does not register them twice.
    # They exist to make the migration to extension-owned wiring
    # incremental; new extensions should leave them True.
    autodiscover_routes: bool = True
    autodiscover_models: bool = True
    autodiscover_middleware: bool = True

    @property
    def package(self) -> str:
        """Return the dotted package this extension's modules live in."""
        if self.package_name:
            return self.package_name
        module = type(self).__module__
        return module.rsplit(".", 1)[0] if "." in module else module

    def module_path(self, suffix: str) -> str:
        """Return ``{package}.server.{suffix}``."""
        return f"{self.package}.server.{suffix}"
