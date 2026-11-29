"""Typed HTTP client over engine contract v1.

Slice 1 covers DIALOGUE (``POST /api/v1/llm/chat``) plus local
embeddings, both gated by probed capabilities. Slice 2 adds
STT (multipart ``POST /transcribe``), TTS (JSON in, WAV bytes
out), art job start/status/result/cancel, and the read-only
model catalogs (LLM/STT/TTS/art) plus explicit LLM
load/unload. Every method raises :class:`EngineUnavailable`
on transport or version failure so callers fall back to the
legacy path. Wire shapes are parsed in ``shapes.py``.
"""

from __future__ import annotations

from typing import Any

import httpx

from projects.uwuchat.server.engine_client.capabilities import (
    EngineCapabilities,
    from_health,
)
from projects.uwuchat.server.engine_client.shapes import (
    art_models,
    b64encode,
    completion_text,
    model_ids,
    stt_files,
    vectors,
    voice_ids,
)

CONTRACT_VERSION = "v1"

PATH_HEALTH = "/api/v1/health"
PATH_CHAT = "/api/v1/llm/chat"
PATH_COMPLETION = "/api/v1/llm/completion"
PATH_EMBED = "/api/embed"
PATH_EMBEDDINGS = "/api/embeddings"
PATH_STT = "/api/v1/stt/transcribe"
PATH_STT_MODELS = "/api/v1/stt/models"
PATH_TTS = "/api/v1/tts/synthesize"
PATH_TTS_MODELS = "/api/v1/tts/models"
PATH_TTS_VOICES = "/api/v1/tts/voices"
PATH_ART_GENERATE = "/api/v1/art/generate"
PATH_ART_STATUS = "/api/v1/art/status/{job_id}"
PATH_ART_RESULT = "/api/v1/art/result/{job_id}"
PATH_ART_CANCEL = "/api/v1/art/cancel/{job_id}"
PATH_ART_MODELS = "/api/v1/art/models"
PATH_LLM_MODELS = "/api/v1/llm/models"
PATH_LLM_LOAD = "/api/v1/llm/load"
PATH_LLM_UNLOAD = "/api/v1/llm/unload"


class EngineUnavailable(RuntimeError):
    """Raised when the engine cannot answer (fallback path)."""


class EngineClient:
    """Minimal typed client; one instance per engine base URL."""

    def __init__(
        self,
        base_url: str,
        api_key: str = "",
        timeout: float = 30.0,
    ) -> None:
        """Bind *base_url* (no network yet, key kept in memory)."""
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._timeout = timeout

    def _headers(self) -> dict[str, str]:
        """Return auth headers (key sent only when configured)."""
        if not self._api_key:
            return {}
        return {"Authorization": f"Bearer {self._api_key}"}

    def _post(self, path: str, payload: dict[str, Any]) -> Any:
        """POST *payload* to *path*; raise when unusable."""
        try:
            response = httpx.post(
                self._base_url + path,
                json=payload,
                headers=self._headers(),
                timeout=self._timeout,
            )
            response.raise_for_status()
        except Exception as exc:
            raise EngineUnavailable(str(exc)) from exc
        return response.json()

    def _post_files(
        self,
        path: str,
        files: dict[str, tuple[str, bytes, str]],
    ) -> Any:
        """POST a multipart upload; raise when unusable."""
        try:
            response = httpx.post(
                self._base_url + path,
                files=files,  # type: ignore[arg-type]
                headers=self._headers(),
                timeout=self._timeout,
            )
            response.raise_for_status()
        except Exception as exc:
            raise EngineUnavailable(str(exc)) from exc
        return response.json()

    def _post_bytes(self, path: str, payload: dict[str, Any]) -> bytes:
        """POST *payload*; return raw bytes; raise when unusable."""
        try:
            response = httpx.post(
                self._base_url + path,
                json=payload,
                headers=self._headers(),
                timeout=self._timeout,
            )
            response.raise_for_status()
        except Exception as exc:
            raise EngineUnavailable(str(exc)) from exc
        return response.content

    def _get(
        self,
        path: str,
        params: dict[str, str] | None = None,
    ) -> Any:
        """GET *path*; raise when unusable."""
        try:
            response = httpx.get(
                self._base_url + path,
                params=params,
                headers=self._headers(),
                timeout=self._timeout,
            )
            response.raise_for_status()
        except Exception as exc:
            raise EngineUnavailable(str(exc)) from exc
        return response.json()

    def _get_bytes(self, path: str) -> bytes:
        """GET *path*; return raw bytes; raise when unusable."""
        try:
            response = httpx.get(
                self._base_url + path,
                headers=self._headers(),
                timeout=self._timeout,
            )
            response.raise_for_status()
        except Exception as exc:
            raise EngineUnavailable(str(exc)) from exc
        return response.content

    def _delete(self, path: str) -> Any:
        """DELETE *path*; raise when unusable."""
        try:
            response = httpx.delete(
                self._base_url + path,
                headers=self._headers(),
                timeout=self._timeout,
            )
            response.raise_for_status()
        except Exception as exc:
            raise EngineUnavailable(str(exc)) from exc
        if not response.content:
            return {}
        return response.json()

    def capabilities(self) -> EngineCapabilities:
        """Probe ``/health`` and return parsed capabilities."""
        return from_health(self._get(PATH_HEALTH))

    def completion(
        self, messages: list[dict[str, str]], model: str = ""
    ) -> str:
        """Run one DIALOGUE completion; return the text."""
        payload: dict[str, Any] = {"messages": messages}
        if model:
            payload["model"] = model
        data = self._post(PATH_CHAT, payload)
        return str(completion_text(data))

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed *texts* via the engine local endpoint."""
        if not texts:
            return []
        try:
            data = self._post(PATH_EMBED, {"input": texts})
            return vectors(data)
        except EngineUnavailable:
            pass
        result: list[list[float]] = []
        for text in texts:
            single = self._post(PATH_EMBEDDINGS, {"input": text})
            parsed = vectors(single)
            result.append(parsed[0] if parsed else [])
        return result

    def transcribe(
        self,
        audio_b64: str,
        filename: str = "audio.wav",
        content_type: str = "audio/wav",
    ) -> str:
        """Transcribe base64 audio; return the text (slice 2)."""
        data = self._post_files(
            PATH_STT, stt_files(audio_b64, filename, content_type)
        )
        if isinstance(data, dict):
            return str(data.get("text", ""))
        return ""

    def synthesize(self, text: str, voice: str = "") -> str:
        """Synthesize *text*; return audio bytes as base64."""
        payload: dict[str, Any] = {"text": text}
        if voice:
            payload["voice"] = voice
        return b64encode(self._post_bytes(PATH_TTS, payload))

    def stt_models(self) -> list[str]:
        """List engine STT model ids (slice 2)."""
        return model_ids(self._get(PATH_STT_MODELS))

    def tts_models(self) -> list[str]:
        """List engine TTS model ids (slice 2)."""
        return model_ids(self._get(PATH_TTS_MODELS))

    def tts_voices(self, model_type: str = "") -> list[str]:
        """List engine TTS voice ids (slice 2)."""
        params = {"model_type": model_type} if model_type else None
        return voice_ids(self._get(PATH_TTS_VOICES, params))

    def art_generate(self, prompt: str, model: str = "") -> str:
        """Start an art job; return its job id (slice 2)."""
        payload: dict[str, Any] = {"prompt": prompt}
        if model:
            payload["model"] = model
        data = self._post(PATH_ART_GENERATE, payload)
        if isinstance(data, dict):
            return str(data.get("job_id", ""))
        return ""

    def art_status(self, job_id: str) -> dict[str, Any]:
        """Return one art job status document (slice 2)."""
        data = self._get(PATH_ART_STATUS.format(job_id=job_id))
        if isinstance(data, dict):
            return dict(data)
        return {}

    def art_result(self, job_id: str, index: int = 0) -> bytes:
        """Return one art result image as PNG bytes (slice 2)."""
        path = PATH_ART_RESULT.format(job_id=job_id)
        if index:
            path = f"{path}/{index}"
        return self._get_bytes(path)

    def art_cancel(self, job_id: str) -> dict[str, Any]:
        """Cancel one art job; return the ack document."""
        data = self._delete(PATH_ART_CANCEL.format(job_id=job_id))
        if isinstance(data, dict):
            return dict(data)
        return {}

    def art_models(self) -> list[dict[str, Any]]:
        """List installed engine art models (slice 2)."""
        return art_models(self._get(PATH_ART_MODELS))

    def llm_models(self) -> list[str]:
        """List engine LLM model ids (slice 2, model catalog)."""
        return model_ids(self._get(PATH_LLM_MODELS))

    def llm_load(self, model_id: str) -> dict[str, Any]:
        """Load one engine LLM model; explicit-only (slice 2)."""
        data = self._post(PATH_LLM_LOAD, {"model_id": model_id})
        if isinstance(data, dict):
            return dict(data)
        return {}

    def llm_unload(self) -> dict[str, Any]:
        """Unload the engine LLM; explicit-only (slice 2)."""
        data = self._post(PATH_LLM_UNLOAD, {})
        if isinstance(data, dict):
            return dict(data)
        return {}


__all__ = [
    "CONTRACT_VERSION",
    "EngineClient",
    "EngineUnavailable",
    "PATH_ART_CANCEL",
    "PATH_ART_GENERATE",
    "PATH_ART_MODELS",
    "PATH_ART_RESULT",
    "PATH_ART_STATUS",
    "PATH_CHAT",
    "PATH_COMPLETION",
    "PATH_EMBED",
    "PATH_EMBEDDINGS",
    "PATH_HEALTH",
    "PATH_LLM_LOAD",
    "PATH_LLM_MODELS",
    "PATH_LLM_UNLOAD",
    "PATH_STT",
    "PATH_STT_MODELS",
    "PATH_TTS",
    "PATH_TTS_MODELS",
    "PATH_TTS_VOICES",
]
