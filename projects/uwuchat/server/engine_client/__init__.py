"""Typed web-side client over engine contract v1.

Framework/product code calls the engine only through this
package (see ``docs/02-target-architecture.md`` §2): no
imports of engine internals (``airunner_engine``,
``airunner_services``) are allowed here — only stdlib plus
``httpx`` over the versioned HTTP/WS surface published in
engine ``docs/api/openapi-contract-v1.md``.

Slice 1: LLM completion (DIALOGUE) plus local embeddings,
gated by probed capabilities. Slice 2: STT transcription and
model list, TTS synthesis and voice list, art job
start/status/result/cancel plus installed-model list, and
the read-only LLM model catalog (load/unload stay explicit
client methods, never auto-wired). The forked engine
internals stay untouched until contract CI is green: 189
web-server modules still import ``airunner_engine`` (among
them dialogue routing, tool execution, image routes, and
embedding recovery), so no fork file is fully replaced yet.
"""

from __future__ import annotations

from projects.uwuchat.server.engine_client.art import (
    engine_art_status,
    start_engine_art_job,
)
from projects.uwuchat.server.engine_client.capabilities import (
    EngineCapabilities,
    is_compatible_contract,
    supports_art,
    supports_dialogue,
    supports_local_embeddings,
    supports_model_management,
    supports_stt,
    supports_tts,
)
from projects.uwuchat.server.engine_client.client import (
    EngineClient,
)
from projects.uwuchat.server.engine_client.dialogue import (
    engine_dialogue_enabled,
    try_engine_completion,
)
from projects.uwuchat.server.engine_client.embeddings import (
    EngineEmbeddingProvider,
    resolve_embedding_provider,
)
from projects.uwuchat.server.engine_client.models import (
    list_engine_llm_models,
)
from projects.uwuchat.server.engine_client.stt import (
    list_engine_stt_models,
    try_engine_transcription,
)
from projects.uwuchat.server.engine_client.tts import (
    list_engine_tts_voices,
    try_engine_synthesis,
)

__all__ = [
    "EngineCapabilities",
    "EngineClient",
    "EngineEmbeddingProvider",
    "engine_art_status",
    "engine_dialogue_enabled",
    "is_compatible_contract",
    "list_engine_llm_models",
    "list_engine_stt_models",
    "list_engine_tts_voices",
    "resolve_embedding_provider",
    "start_engine_art_job",
    "supports_art",
    "supports_dialogue",
    "supports_local_embeddings",
    "supports_model_management",
    "supports_stt",
    "supports_tts",
    "try_engine_completion",
    "try_engine_synthesis",
    "try_engine_transcription",
]
