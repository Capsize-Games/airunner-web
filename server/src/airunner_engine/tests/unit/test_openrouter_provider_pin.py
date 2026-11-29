"""Regression tests for OpenRouter provider selection.

These tests inspect configuration and request payloads only. They do
not establish account access, available credit, or live generation.
"""

import pytest

from airunner_engine.cloud.llm.model_builders import (
    _provider_order_for_model,
    create_openrouter_model,
)
from airunner_engine.conf.model_settings import (
    CLAUDE_HAIKU_MODEL,
    GOOGLE_GEMINI_FLASH_MODEL,
    MUSE_SPARK_CONTRIBUTOR_MODEL,
)

class TestOpenRouterProviderPin:
    """Provider defaults and explicit overrides reach the request."""

    def test_pins_to_google_vertex(self) -> None:
        """Preserve the existing Claude pin and disabled fallbacks."""
        model = create_openrouter_model(
            api_key="dummy",
            model_name=CLAUDE_HAIKU_MODEL,
        )
        assert model.extra_body == {
            "provider": {
                "order": ["google-vertex"],
                "allow_fallbacks": False,
            },
        }

    def test_pin_applies_regardless_of_model_name(self) -> None:
        """Preserve the existing Gemini provider selection."""
        model = create_openrouter_model(
            api_key="dummy",
            model_name=GOOGLE_GEMINI_FLASH_MODEL,
        )
        assert model.extra_body["provider"]["order"] == ["google-vertex"]
        assert model.extra_body["provider"]["allow_fallbacks"] is False

    def test_unknown_model_auto_routes(self) -> None:
        """Picker selections must not inherit the google-vertex pin."""
        assert _provider_order_for_model("demo/model") is None

    def test_unknown_model_omits_provider_order(self) -> None:
        """Auto-routed requests allow fallbacks without an order."""
        model = create_openrouter_model(
            api_key="dummy",
            model_name="demo/model",
        )
        assert model.extra_body == {
            "provider": {"allow_fallbacks": True},
        }

    def test_unpinned_vendor_auto_routes(self) -> None:
        """Vendor ids without a pin auto-route like any catalog pick."""
        assert (
            _provider_order_for_model("deepseek/deepseek-v4") is None
        )

    def test_muse_defaults_to_native_provider(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """muse-spark pins to Meta, its only endpoint."""
        monkeypatch.delenv("AIRUNNER_MUSE_PROVIDER", raising=False)
        assert _provider_order_for_model(
            MUSE_SPARK_CONTRIBUTOR_MODEL) == ["meta"]

    def test_muse_provider_is_configurable(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """A future second host must not need a code change."""
        monkeypatch.setenv("AIRUNNER_MUSE_PROVIDER", "other")
        assert _provider_order_for_model(
            MUSE_SPARK_CONTRIBUTOR_MODEL) == ["other"]

    def test_muse_pin_reaches_request_payload(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """The muse pin must reach the outgoing provider body."""
        monkeypatch.delenv("AIRUNNER_MUSE_PROVIDER", raising=False)
        model = create_openrouter_model(
            api_key="dummy",
            model_name=MUSE_SPARK_CONTRIBUTOR_MODEL,
        )
        assert model.extra_body["provider"]["order"] == ["meta"]
        assert model.extra_body["provider"]["allow_fallbacks"] is False
