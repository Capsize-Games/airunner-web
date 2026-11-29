"""Art routing via the typed engine client.

The engine path is strictly opt-in: ``UWUCHAT_ENGINE_BASE_URL``
empty (the default) keeps the legacy path byte-identical.
When configured, a probed capability refusal or any transport
failure returns ``None`` so the caller falls back to legacy
instead of failing mid-request. Jobs stay poll-based: start
returns a job id, status/result read it back.
"""

from __future__ import annotations

import logging
from typing import Any

from projects.uwuchat.server.engine_client.capabilities import (
    supports_art,
)
from projects.uwuchat.server.engine_client.client import (
    EngineUnavailable,
)
from projects.uwuchat.server.engine_client.dialogue import (
    make_client,
)

logger = logging.getLogger(__name__)


def start_engine_art_job(
    prompt: str,
    model: str = "",
    environ: dict[str, str] | None = None,
) -> str | None:
    """Start one engine art job; ``None`` means legacy."""
    client = make_client(environ)
    if client is None:
        return None
    try:
        if not supports_art(client.capabilities()):
            return None
        job_id = client.art_generate(prompt, model)
        return job_id if job_id else None
    except EngineUnavailable as exc:
        logger.warning("Engine art fell back (%s)", type(exc).__name__)
        return None
    except Exception as exc:  # never break callers on engine path
        logger.warning("Engine art fell back (%s)", type(exc).__name__)
        return None


def engine_art_status(
    job_id: str,
    environ: dict[str, str] | None = None,
) -> dict[str, Any] | None:
    """Read one engine art job status; ``None`` means legacy."""
    client = make_client(environ)
    if client is None:
        return None
    try:
        if not supports_art(client.capabilities()):
            return None
        return client.art_status(job_id)
    except EngineUnavailable as exc:
        logger.warning("Engine art status fell back (%s)",
                       type(exc).__name__)
        return None
    except Exception as exc:  # never break callers on engine path
        logger.warning("Engine art status fell back (%s)",
                       type(exc).__name__)
        return None


__all__ = [
    "engine_art_status",
    "start_engine_art_job",
]
