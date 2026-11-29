"""Internal helpers for FastAPI app setup — imported by server.py."""

from __future__ import annotations

import os
from typing import Any

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.types import Scope

from airunner_engine.runtimes.bootstrap import build_runtime_registry


def _attach_existing_registry(app: FastAPI, app_instance: Any) -> bool:
    """Attach an existing runtime registry if present. Returns True if done."""
    existing = (
        getattr(app_instance, "runtime_registry", None)
        if app_instance
        else None
    )
    if existing is not None:
        app.state.runtime_registry = existing
        return True
    return False


def _build_and_attach_registry(app: FastAPI, app_instance: Any) -> None:
    """Build and attach a new runtime registry."""
    from .server import logger, _resolve_runtime_registry

    try:
        app.state.runtime_registry = build_runtime_registry(
            app_instance=app_instance
        )
    except Exception:
        logger.exception("Failed to build runtime registry")
    if app_instance is None:
        app.state.runtime_registry = _resolve_runtime_registry(app_instance)
        return
    if app.state.runtime_registry is not None:
        try:
            setattr(
                app_instance, "runtime_registry", app.state.runtime_registry
            )
        except Exception:
            logger.debug("Unable to attach runtime registry to app instance")


def _setup_registry_and_lifecycle(app: FastAPI, app_instance: Any) -> None:
    """Attach runtime registry and lifecycle service to app state."""
    from .server import _resolve_lifecycle_service

    if not _attach_existing_registry(app, app_instance):
        _build_and_attach_registry(app, app_instance)
    if app_instance:
        app.state.airunner_app = app_instance
        app.state.lifecycle_service = _resolve_lifecycle_service(app_instance)


def _setup_signal_bridges(app_instance: Any) -> None:
    """Register index-progress and model-status bridges."""
    if app_instance is None:
        return
    from airunner_engine.api.routes.knowledge_base_index import (
        _register_signal_handlers,
    )
    from airunner_engine.api.routes.models_status import (
        _register_model_status_handlers,
    )

    _register_signal_handlers(app_instance)
    _register_model_status_handlers(app_instance)


def _register_watchers(app_instance: Any) -> None:
    """Start file-system watchers — images, loras, models, kb, embeddings.

    Skipped entirely in cloud deployments (file-system watchers are an
    edge-only feature) or when filesystem ingestion is disabled (the
    object_storage extension switches the app to upload-only / S3 mode).
    """
    if app_instance is None:
        return
    from airunner_engine.settings import is_cloud
    from airunner_engine.storage import filesystem_ingestion_enabled

    if is_cloud():
        return
    if not filesystem_ingestion_enabled():
        return
    _start_all_watchers()


def _start_all_watchers() -> None:
    """Start each individual file-system watcher."""
    from airunner_engine.api.routes.images import _start_watcher as _img
    from airunner_engine.api.routes.lora_watch import _start_watcher as _lora
    from airunner_engine.api.routes.embeddings_watch import (
        _start_watcher as _emb,
    )
    from airunner_engine.api.routes.knowledge_base_watch import (
        _start_watcher as _kb,
    )
    from airunner_engine.api.routes.models_watch import (
        _start_watcher as _mdl,
    )

    _img()
    _lora()
    _emb()
    _kb()
    _mdl()


class _SpaStaticFiles(StaticFiles):
    """Static files with SPA fallback for client-side routes.

    ``html=True`` only serves ``index.html`` for directories,
    so a deep link or refresh on a client route (``/login``,
    ``/register``) 404s. Unmatched non-API paths fall back to
    ``index.html`` and the client router takes over; unmatched
    ``api/`` paths keep their JSON 404 so a missing endpoint
    never masquerades as the app shell.
    """

    async def get_response(
        self, path: str, scope: Scope
    ) -> Response:
        """Serve *path*, falling back to the SPA entry point."""
        try:
            return await super().get_response(path, scope)
        except HTTPException as exc:
            if exc.status_code != 404 or path.startswith("api/"):
                raise
            return await super().get_response("index.html", scope)


def _mount_static_files(app: FastAPI) -> None:
    """Serve the built client SPA from the app when a build is present.

    Optional and guarded: in containerised deployments the SPA is served by
    the edge proxy (Caddy) and in local dev by the Vite dev server, so there
    is usually no build directory and this is a no-op. Set
    ``AIRUNNER_STATIC_DIR`` to serve a build directly from the API process.

    Mounted last (after API routes) at ``/`` so client-side
    routing falls back to ``index.html`` while ``/api/*`` routes still win.
    """
    static_dir = os.environ.get("AIRUNNER_STATIC_DIR", "").strip()
    if not static_dir or not os.path.isdir(static_dir):
        return
    app.mount(
        "/",
        _SpaStaticFiles(directory=static_dir, html=True),
        name="static",
    )
