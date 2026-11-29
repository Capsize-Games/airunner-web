"""Embeddings via the typed engine client (local default).

Implements the duck-typed interface expected by
``pgvector_store.py`` (``embed_documents`` / ``embed_query``)
so call sites swap without logic changes. Selection rule:
explicit ``UWUCHAT_ENGINE_EMBEDDINGS=openrouter`` keeps the
cloud ``OpenRouterEmbeddingProvider``; otherwise the engine
local endpoint answers when capable, else ``None`` signals
the caller to keep its current default. No network happens
at construction or selection time.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Any, Literal

from projects.uwuchat.server.engine_client.capabilities import (
    supports_local_embeddings,
)
from projects.uwuchat.server.engine_client.client import (
    EngineClient,
    EngineUnavailable,
)
from projects.uwuchat.server.engine_client.dialogue import (
    make_client,
)

EMBEDDINGS_MODE_ENV = "UWUCHAT_ENGINE_EMBEDDINGS"
_BATCH_SIZE = 100


class EngineEmbeddingProvider:
    """Embed through the engine local endpoint (1024-dim)."""

    def __init__(self, client: EngineClient) -> None:
        """Bind *client* (no network yet)."""
        self._client = client

    def embed_documents(
        self,
        texts: list[str],
        priority: Literal["live", "bulk"] = "live",
    ) -> list[list[float]]:
        """Embed a batch of documents (duck-typed interface)."""
        _ = priority
        if not texts:
            return []
        vectors: list[list[float]] = []
        for i in range(0, len(texts), _BATCH_SIZE):
            batch = texts[i : i + _BATCH_SIZE]
            vectors.extend(self._client.embed(batch))
        return vectors

    def embed_query(self, text: str) -> list[float]:
        """Embed one query string."""
        vectors = self._client.embed([text])
        return list(vectors[0]) if vectors else []


def resolve_embedding_provider(
    environ: Mapping[str, str] | None = None,
) -> Any | None:
    """Return the engine provider, or ``None`` (keep default)."""
    env = os.environ if environ is None else environ
    mode = str(env.get(EMBEDDINGS_MODE_ENV, "local")).strip()
    if mode == "openrouter":
        return None
    client = make_client(env)
    if client is None:
        return None
    try:
        if not supports_local_embeddings(client.capabilities()):
            return None
    except EngineUnavailable:
        return None
    return EngineEmbeddingProvider(client)


__all__ = [
    "EMBEDDINGS_MODE_ENV",
    "EngineEmbeddingProvider",
    "resolve_embedding_provider",
]
