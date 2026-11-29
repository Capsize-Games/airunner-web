"""Shared fixtures for Social extension tests.

Mocks `SocialProvider._request` so tests don't require a live
capsize-social instance.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest


@pytest.fixture
def mock_provider() -> Any:
    """Return a `SocialProvider` whose `_request` is mocked."""
    from extensions.social.server.provider import SocialProvider

    provider = SocialProvider(
        base_url="http://mock-social:8880", api_key="test-api-key"
    )
    provider._request = AsyncMock()
    return provider
