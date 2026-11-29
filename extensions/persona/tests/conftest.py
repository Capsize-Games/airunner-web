"""Shared fixtures for Persona extension tests.

Mocks `PersonaProvider._request` so tests don't require a live
capsize-persona instance.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest


@pytest.fixture
def mock_provider() -> Any:
    """Return a `PersonaProvider` whose `_request` is mocked."""
    from extensions.persona.server.provider import PersonaProvider

    provider = PersonaProvider(
        base_url="http://mock-persona:8879", api_key="test-api-key"
    )
    provider._request = AsyncMock()
    return provider
