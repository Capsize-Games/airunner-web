"""Social provider - queries the capsize-social API.

Usage::

    provider = SocialProvider()
    accounts = await provider.list_bluesky_accounts()
    await provider.post_bluesky(accounts[0]["id"], "hello")
"""

from __future__ import annotations

import os
from typing import Any

import aiohttp
from airunner_engine.settings import AIRUNNER_LOG_LEVEL
from airunner_engine.utils.application import get_logger


def _default_base_url() -> str:
    return os.environ.get("SOCIAL_BASE_URL", "http://127.0.0.1:8880")


def _default_api_key() -> str:
    return os.environ.get("SOCIAL_API_KEY", "")


class SocialProvider:
    """Client for the capsize-social account-actions service.

    Attributes:
        base_url: Root URL of the capsize-social instance
            (default: ``$SOCIAL_BASE_URL`` or
            ``http://127.0.0.1:8880``).
        api_key: API key sent as ``X-API-Key`` header
            (default: ``$SOCIAL_API_KEY``).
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
                "SocialProvider initialized without an API key "
                "(SOCIAL_API_KEY is empty). All requests to %s will "
                "fail with 401 Unauthorized.",
                self.base_url,
            )

    async def list_bluesky_accounts(self) -> list[dict[str, Any]]:
        """List all Bluesky accounts capsize-social knows about."""
        data = await self._request("GET", "/api/bluesky-accounts")
        return list(data)

    async def post_bluesky(self, account_id: int, text: str) -> None:
        """Post `text` to Bluesky as `account_id`."""
        await self._request(
            "POST",
            f"/api/bluesky-accounts/{account_id}/post",
            json_body={"text": text},
        )

    async def list_discord_servers(self) -> list[dict[str, Any]]:
        """List all Discord servers capsize-social knows about."""
        data = await self._request("GET", "/api/discord-servers")
        return list(data)

    async def send_discord_message(
        self,
        server_id: int,
        content: str,
        channel_id: str | None = None,
    ) -> None:
        """Send `content` to `channel_id` (default: the server's test
        channel).
        """
        await self._request(
            "POST",
            f"/api/discord-servers/{server_id}/send-message",
            json_body={"content": content, "channel_id": channel_id},
        )

    async def get_discord_gateway_token(self, server_id: int) -> str:
        """Return the decrypted bot token for a persistent gateway
        connection.

        Not a broader trust boundary than any other call under the
        same API key — capsize-social's own docstring on this
        endpoint explains why.
        """
        data = await self._request(
            "GET", f"/api/discord-servers/{server_id}/gateway-token"
        )
        return str(data["bot_token"])

    def _log_if_unauthorized(
        self, method: str, url: str, status: int
    ) -> None:
        if status != 401:
            return
        self._logger.error(
            "Social service 401 Unauthorized for %s %s. API key is %s.",
            method,
            url,
            "configured" if self.api_key else "MISSING",
        )

    async def _parse(self, method: str, url: str, resp: Any) -> Any:
        self._log_if_unauthorized(method, url, resp.status)
        resp.raise_for_status()
        return None if resp.status == 204 else await resp.json()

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
            return await self._parse(method, url, resp)
