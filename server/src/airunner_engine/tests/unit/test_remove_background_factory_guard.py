"""Factory-job guard for the remove-background route."""

import pytest

from airunner_engine.api.routes.rpc_art import (
    _rpc_art_remove_background,
)


@pytest.mark.asyncio
async def test_factory_job_refused() -> None:
    """Factory jobs get 403 without touching the model."""
    result = await _rpc_art_remove_background(
        {"image_b64": "eA==", "factory_job": True}
    )
    assert result["status"] == 403
    assert "non-commercial" in result["body"]["error"]


@pytest.mark.asyncio
async def test_missing_image_still_400() -> None:
    """Non-factory requests without an image still get 400."""
    result = await _rpc_art_remove_background({})
    assert result["status"] == 400
