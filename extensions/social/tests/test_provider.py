"""Unit tests for `SocialProvider`.

All tests use a mocked `_request` method so they don't require a live
capsize-social instance.
"""

from __future__ import annotations

import pytest


class TestSocialProvider:
    """Test suite for the SocialProvider class."""

    @pytest.mark.asyncio
    async def test_list_bluesky_accounts(self, mock_provider):
        mock_provider._request.return_value = [{"id": 1, "label": "Main"}]

        result = await mock_provider.list_bluesky_accounts()

        assert result == [{"id": 1, "label": "Main"}]
        mock_provider._request.assert_awaited_once_with(
            "GET", "/api/bluesky-accounts"
        )

    @pytest.mark.asyncio
    async def test_post_bluesky(self, mock_provider):
        await mock_provider.post_bluesky(1, "hello")

        mock_provider._request.assert_awaited_once_with(
            "POST",
            "/api/bluesky-accounts/1/post",
            json_body={"text": "hello"},
        )

    @pytest.mark.asyncio
    async def test_list_discord_servers(self, mock_provider):
        mock_provider._request.return_value = [{"id": 1, "label": "capsize"}]

        result = await mock_provider.list_discord_servers()

        assert result == [{"id": 1, "label": "capsize"}]

    @pytest.mark.asyncio
    async def test_send_discord_message_defaults_channel(
        self, mock_provider
    ):
        await mock_provider.send_discord_message(1, "hi")

        mock_provider._request.assert_awaited_once_with(
            "POST",
            "/api/discord-servers/1/send-message",
            json_body={"content": "hi", "channel_id": None},
        )

    @pytest.mark.asyncio
    async def test_send_discord_message_explicit_channel(
        self, mock_provider
    ):
        await mock_provider.send_discord_message(1, "hi", channel_id="99")

        mock_provider._request.assert_awaited_once_with(
            "POST",
            "/api/discord-servers/1/send-message",
            json_body={"content": "hi", "channel_id": "99"},
        )

    @pytest.mark.asyncio
    async def test_get_discord_gateway_token(self, mock_provider):
        mock_provider._request.return_value = {"bot_token": "secret-tok"}

        result = await mock_provider.get_discord_gateway_token(1)

        assert result == "secret-tok"
        mock_provider._request.assert_awaited_once_with(
            "GET", "/api/discord-servers/1/gateway-token"
        )
