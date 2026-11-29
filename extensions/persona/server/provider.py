"""Persona provider - queries the capsize-persona API.

Usage::

    provider = PersonaProvider()
    result = await provider.reply("jarvis", "discord:1", "hi", "alice")
"""

from __future__ import annotations

import os
from typing import Any

import aiohttp
from airunner_engine.settings import AIRUNNER_LOG_LEVEL
from airunner_engine.utils.application import get_logger
from airunner_engine.utils.async_utils import run_async

__all__ = ["PersonaProvider", "run_async"]


def _default_base_url() -> str:
    return os.environ.get("PERSONA_BASE_URL", "http://127.0.0.1:8879")


def _default_api_key() -> str:
    return os.environ.get("PERSONA_API_KEY", "")


class PersonaProvider:
    """Client for the capsize-persona voice+memory service.

    Attributes:
        base_url: Root URL of the capsize-persona instance
            (default: ``$PERSONA_BASE_URL`` or
            ``http://127.0.0.1:8879``).
        api_key: API key sent as ``X-API-Key`` header
            (default: ``$PERSONA_API_KEY``).
    """

    def __init__(
        self, base_url: str | None = None, api_key: str | None = None
    ) -> None:
        self.base_url = (
            base_url.rstrip("/") if base_url else _default_base_url()
        )
        self.api_key = (
            api_key if api_key is not None else _default_api_key()
        )
        self._logger = get_logger(
            self.__class__.__name__, AIRUNNER_LOG_LEVEL
        )
        if not self.api_key:
            self._logger.warning(
                "PersonaProvider initialized without an API key "
                "(PERSONA_API_KEY is empty). All requests to %s will "
                "fail with 401 Unauthorized.",
                self.base_url,
            )

    async def reply(
        self,
        persona_name: str,
        conversation_key: str,
        message: str,
        author: str,
        speaker_name: str,
        source_is_private: bool = False,
        platform: str | None = None,
        room_type: str | None = None,
        room_key: str | None = None,
        room_display_name: str | None = None,
        speaker_id: str | None = None,
    ) -> dict[str, Any]:
        """Generate a voice-matched, safety-gated, memory-informed reply.

        `speaker_name` is what the persona calls itself in this reply
        (e.g. "capsize" on Discord, "Joe" on joecurlee.com) - required
        by capsize-persona's `ReplyRequest` schema. `platform`/
        `room_type`/`room_key`/`room_display_name`/`speaker_id` are
        optional room-identity fields (see capsize-persona's
        `RoomIdentity` schema) - omit them to fall back to
        `conversation_key` as an opaque room key, same as before this
        parameter existed.
        """
        persona_id = await self._resolve(persona_name)
        return await self._request(
            "POST",
            f"/api/personas/{persona_id}/reply",
            json_body={
                "conversation_key": conversation_key,
                "message": message,
                "author": author,
                "speaker_name": speaker_name,
                "source_is_private": source_is_private,
                "platform": platform,
                "room_type": room_type,
                "room_key": room_key,
                "room_display_name": room_display_name,
                "speaker_id": speaker_id,
            },
        )

    async def should_interject(
        self,
        persona_name: str,
        conversation_key: str,
        message: str,
        author: str,
        platform: str | None = None,
        room_type: str | None = None,
        room_key: str | None = None,
        room_display_name: str | None = None,
        speaker_id: str | None = None,
    ) -> bool:
        """Ask whether the persona should reply to an ambient message."""
        persona_id = await self._resolve(persona_name)
        data = await self._request(
            "POST",
            f"/api/personas/{persona_id}/should-interject",
            json_body={
                "conversation_key": conversation_key,
                "message": message,
                "author": author,
                "platform": platform,
                "room_type": room_type,
                "room_key": room_key,
                "room_display_name": room_display_name,
                "speaker_id": speaker_id,
            },
        )
        return bool(data["interject"])

    async def remember(
        self,
        persona_name: str,
        conversation_key: str,
        fact: str,
        is_sensitive: bool = False,
    ) -> dict[str, Any]:
        """Store a fact the caller already knows, bypassing extraction."""
        persona_id = await self._resolve(persona_name)
        return await self._request(
            "POST",
            f"/api/personas/{persona_id}/memory",
            json_body={
                "conversation_key": conversation_key,
                "fact_text": fact,
                "is_sensitive": is_sensitive,
            },
        )

    async def recall(
        self, persona_name: str, conversation_key: str
    ) -> list[dict[str, Any]]:
        """List facts stored for one persona's conversation."""
        persona_id = await self._resolve(persona_name)
        data = await self._request(
            "GET",
            f"/api/personas/{persona_id}/memory",
            params={"conversation_key": conversation_key},
        )
        return list(data)

    async def _create_persona(
        self, persona_name: str, style_guide: str, exemplars: list[str]
    ) -> None:
        await self._request(
            "POST",
            "/api/personas",
            json_body={
                "name": persona_name,
                "style_guide": style_guide,
                "exemplars": exemplars,
                "safety_categories": [],
                "safety_threshold": 1.0,
            },
        )

    async def ensure_persona(
        self, persona_name: str, style_guide: str, exemplars: list[str]
    ) -> None:
        """Create `persona_name` if it doesn't exist yet.

        For a caller that only needs memory (`remember`/`recall`), not
        `reply` - `style_guide`/`exemplars` only shape reply's voice
        generation, so a minimal or placeholder value is fine here.
        """
        try:
            await self._resolve(persona_name)
        except aiohttp.ClientResponseError as exc:
            if exc.status != 404:
                raise
            await self._create_persona(persona_name, style_guide, exemplars)

    async def _resolve(self, persona_name: str) -> int:
        data = await self._request(
            "GET", f"/api/personas/by-name/{persona_name}"
        )
        return int(data["id"])

    def _log_if_unauthorized(self, method: str, url: str, status: int) -> None:
        if status != 401:
            return
        self._logger.error(
            "Persona service 401 Unauthorized for %s %s. API key is %s.",
            method,
            url,
            "configured" if self.api_key else "MISSING",
        )

    async def _request(
        self,
        method: str,
        path: str,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> Any:
        url = f"{self.base_url}{path}"
        headers = {"Accept": "application/json", "X-API-Key": self.api_key}
        timeout = aiohttp.ClientTimeout(total=30.0)
        async with (
            aiohttp.ClientSession(timeout=timeout) as session,
            session.request(
                method, url, params=params, json=json_body, headers=headers
            ) as resp,
        ):
            self._log_if_unauthorized(method, url, resp.status)
            resp.raise_for_status()
            return await resp.json()
