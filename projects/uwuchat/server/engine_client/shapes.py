"""Wire-shape parsing for engine contract v1 payloads.

Pure functions only (no network, no engine imports), so the
contract tests pin every shape without touching HTTP. Each
helper tolerates the documented v1 response first and the
known compat/legacy variant second; anything else yields the
empty value so callers fall back instead of crashing.
"""

from __future__ import annotations

import base64
from typing import Any


def completion_text(data: Any) -> str:
    """Return the text of a chat completion payload.

    Contract v1 serves ``{"content": ...}``; the OpenAI
    ``choices`` shape is tolerated for compat endpoints.
    """
    if not isinstance(data, dict):
        return ""
    if isinstance(data.get("content"), str):
        return str(data.get("content"))
    if isinstance(data.get("text"), str):
        return str(data.get("text"))
    choices = data.get("choices", [])
    if isinstance(choices, list) and choices:
        first = choices[0]
        if isinstance(first, dict):
            message = first.get("message", {})
            if isinstance(message, dict):
                return str(message.get("content", ""))
            return str(first.get("text", ""))
    return ""


def vectors(data: Any) -> list[list[float]]:
    """Return embedding vectors of an embeddings payload.

    Contract v1 serves ``{"embeddings": [...]}`` on
    ``/api/embed`` and ``{"embedding": [...]}`` on the legacy
    ``/api/embeddings`` shape; OpenAI ``data`` is tolerated.
    """
    if not isinstance(data, dict):
        return []
    raw_lists = data.get("embeddings")
    if isinstance(raw_lists, list):
        return [_floats(v) for v in raw_lists if isinstance(v, list)]
    single = data.get("embedding")
    if isinstance(single, list):
        return [_floats(single)]
    items = data.get("data", [])
    parsed: list[list[float]] = []
    if isinstance(items, list):
        for item in items:
            if isinstance(item, dict):
                raw = item.get("embedding", [])
                if isinstance(raw, list):
                    parsed.append(_floats(raw))
    return parsed


def _floats(raw: list) -> list[float]:
    """Coerce one raw vector to floats."""
    return [float(x) for x in raw]


def model_ids(data: Any) -> list[str]:
    """Return model ids of a model-catalog payload.

    Contract v1 model lists (LLM, STT, TTS, art registry) are
    JSON arrays of ``{"id": ...}``; a ``{"models": [...]}``
    dict is tolerated for forward compatibility.
    """
    if isinstance(data, dict):
        data = data.get("models", [])
    if not isinstance(data, list):
        return []
    ids: list[str] = []
    for entry in data:
        if isinstance(entry, dict) and entry.get("id"):
            ids.append(str(entry["id"]))
        elif isinstance(entry, str) and entry:
            ids.append(entry)
    return ids


def voice_ids(data: Any) -> list[str]:
    """Return voice ids of a ``GET /api/v1/tts/voices`` payload."""
    if not isinstance(data, dict):
        return []
    raw = data.get("voices", [])
    if not isinstance(raw, list):
        return []
    return [str(v) for v in raw if isinstance(v, str) and v]


def art_models(data: Any) -> list[dict[str, Any]]:
    """Return installed art models of ``GET /api/v1/art/models``.

    The v1 payload is ``{"models": [...], ...}``; each entry
    keeps its ``id``/``name``/``path`` so callers can pass
    ``path`` back as ``POST /generate``'s ``model`` value.
    """
    if not isinstance(data, dict):
        return []
    raw = data.get("models", [])
    if not isinstance(raw, list):
        return []
    return [dict(e) for e in raw if isinstance(e, dict)]


def b64encode(raw: bytes) -> str:
    """Encode binary audio/image bytes as base64 text."""
    return base64.b64encode(raw).decode("ascii")


def stt_files(
    audio_b64: str,
    filename: str = "audio.wav",
    content_type: str = "audio/wav",
) -> dict[str, tuple[str, bytes, str]]:
    """Build the multipart ``files`` map for ``POST /transcribe``.

    The v1 STT route takes a file upload (not JSON), so the
    base64 audio the web tree passes around is decoded here.
    """
    return {
        "audio": (filename, base64.b64decode(audio_b64), content_type)
    }


__all__ = [
    "art_models",
    "b64encode",
    "completion_text",
    "model_ids",
    "stt_files",
    "vectors",
    "voice_ids",
]
