"""Unit tests for `PersonaProvider`.

All tests use a mocked `_request` method so they don't require a live
capsize-persona instance.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import aiohttp
import pytest


def _response_error(status: int) -> aiohttp.ClientResponseError:
    return aiohttp.ClientResponseError(
        request_info=MagicMock(), history=(), status=status
    )


class TestPersonaProvider:
    """Test suite for the PersonaProvider class."""

    @pytest.mark.asyncio
    async def test_reply_resolves_name_then_calls_reply(
        self, mock_provider
    ):
        mock_provider._request.side_effect = [
            {"id": 7, "name": "jarvis"},
            {"reply_text": "hey", "status": "sent"},
        ]

        result = await mock_provider.reply(
            "jarvis", "discord:1", "hi", "alice", "jarvis"
        )

        assert result["reply_text"] == "hey"
        first_call = mock_provider._request.call_args_list[0]
        assert first_call.args == ("GET", "/api/personas/by-name/jarvis")
        second_call = mock_provider._request.call_args_list[1]
        assert second_call.args == ("POST", "/api/personas/7/reply")

    @pytest.mark.asyncio
    async def test_reply_sends_speaker_name(self, mock_provider):
        """capsize-persona's ReplyRequest requires speaker_name - a
        request missing it 422s server-side."""
        mock_provider._request.side_effect = [
            {"id": 7, "name": "jarvis"},
            {"reply_text": "hey", "status": "sent"},
        ]

        await mock_provider.reply(
            "jarvis", "discord:1", "hi", "alice", "capsize"
        )

        second_call = mock_provider._request.call_args_list[1]
        assert second_call.kwargs["json_body"]["speaker_name"] == "capsize"

    @pytest.mark.asyncio
    async def test_reply_sends_room_identity_fields(self, mock_provider):
        mock_provider._request.side_effect = [
            {"id": 7, "name": "jarvis"},
            {"reply_text": "hey", "status": "sent"},
        ]

        await mock_provider.reply(
            "jarvis",
            "discord:1",
            "hi",
            "alice",
            "capsize",
            platform="discord",
            room_type="channel",
            room_key="guild:channel",
            room_display_name="general",
            speaker_id="u1",
        )

        body = mock_provider._request.call_args_list[1].kwargs["json_body"]
        assert body["platform"] == "discord"
        assert body["room_type"] == "channel"
        assert body["room_key"] == "guild:channel"
        assert body["room_display_name"] == "general"
        assert body["speaker_id"] == "u1"

    @pytest.mark.asyncio
    async def test_reply_room_identity_fields_default_to_none(
        self, mock_provider
    ):
        mock_provider._request.side_effect = [
            {"id": 7, "name": "jarvis"},
            {"reply_text": "hey", "status": "sent"},
        ]

        await mock_provider.reply("jarvis", "discord:1", "hi", "alice", "c")

        body = mock_provider._request.call_args_list[1].kwargs["json_body"]
        assert body["platform"] is None
        assert body["room_key"] is None
        assert body["speaker_id"] is None

    @pytest.mark.asyncio
    async def test_should_interject_returns_true(self, mock_provider):
        mock_provider._request.side_effect = [
            {"id": 7, "name": "jarvis"},
            {"interject": True},
        ]

        result = await mock_provider.should_interject(
            "jarvis", "discord:1", "what does everyone think?", "alice"
        )

        assert result is True
        second_call = mock_provider._request.call_args_list[1]
        assert second_call.args == (
            "POST",
            "/api/personas/7/should-interject",
        )

    @pytest.mark.asyncio
    async def test_should_interject_returns_false(self, mock_provider):
        mock_provider._request.side_effect = [
            {"id": 7, "name": "jarvis"},
            {"interject": False},
        ]

        result = await mock_provider.should_interject(
            "jarvis", "discord:1", "lol same", "bob"
        )

        assert result is False

    @pytest.mark.asyncio
    async def test_remember_resolves_name_then_posts_fact(
        self, mock_provider
    ):
        mock_provider._request.side_effect = [
            {"id": 3, "name": "jarvis"},
            {"id": 1, "conversation_key": "discord:1", "fact_text": "f"},
        ]

        result = await mock_provider.remember("jarvis", "discord:1", "f")

        assert result["fact_text"] == "f"
        second_call = mock_provider._request.call_args_list[1]
        assert second_call.args == ("POST", "/api/personas/3/memory")

    @pytest.mark.asyncio
    async def test_recall_returns_fact_list(self, mock_provider):
        mock_provider._request.side_effect = [
            {"id": 3, "name": "jarvis"},
            [{"id": 1, "fact_text": "f"}],
        ]

        result = await mock_provider.recall("jarvis", "discord:1")

        assert result == [{"id": 1, "fact_text": "f"}]

    @pytest.mark.asyncio
    async def test_ensure_persona_creates_when_missing(self, mock_provider):
        mock_provider._request.side_effect = [
            _response_error(404),
            {"id": 9, "name": "x"},
        ]

        await mock_provider.ensure_persona("x", "guide", ["ex"])

        assert mock_provider._request.call_count == 2
        create_call = mock_provider._request.call_args_list[1]
        assert create_call.args == ("POST", "/api/personas")
        assert create_call.kwargs["json_body"]["name"] == "x"
        assert create_call.kwargs["json_body"]["style_guide"] == "guide"

    @pytest.mark.asyncio
    async def test_ensure_persona_is_a_noop_when_it_exists(
        self, mock_provider
    ):
        mock_provider._request.side_effect = [{"id": 9, "name": "x"}]

        await mock_provider.ensure_persona("x", "guide", ["ex"])

        assert mock_provider._request.call_count == 1

    @pytest.mark.asyncio
    async def test_ensure_persona_reraises_non_404_errors(
        self, mock_provider
    ):
        mock_provider._request.side_effect = _response_error(500)

        with pytest.raises(aiohttp.ClientResponseError):
            await mock_provider.ensure_persona("x", "guide", ["ex"])
