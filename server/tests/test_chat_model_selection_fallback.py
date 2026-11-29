"""Legacy passthrough and clear-selection for chat model picks."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from airunner_engine.llm import chat_model_selection as mod


def _row(**fields):
    """Return a mock ORM row with the given attributes."""
    row = MagicMock()
    for key, value in fields.items():
        setattr(row, key, value)
    return row


def _settings():
    return patch(
        "airunner_engine.database.models.llm_generator_settings."
        "LLMGeneratorSettings",
    )


class TestLegacyPassthrough:
    def _resolve_without_catalog(self, value: str):
        with patch(
            "airunner_engine.llm.chat_model_selection._catalog_has",
            side_effect=AssertionError("catalog consulted"),
        ), patch(
            "airunner_engine.llm.chat_model_selection._catalog_empty",
            side_effect=AssertionError("catalog consulted"),
        ):
            return mod.resolve_chat_model(value)

    def test_absolute_path_passes_through(self) -> None:
        assert (
            self._resolve_without_catalog("/models/qwen.gguf") is None
        )

    def test_bare_model_filename_passes_through(self) -> None:
        assert self._resolve_without_catalog("qwen3-14b-q8_0.gguf") is None

    def test_windows_path_passes_through(self) -> None:
        assert (
            self._resolve_without_catalog("C:\\models\\qwen.gguf") is None
        )

    def test_nested_relative_path_passes_through(self) -> None:
        assert (
            self._resolve_without_catalog("models/local/qwen") is None
        )


class TestClearSelection:
    def test_blank_clears_saved_pick(self) -> None:
        with _settings() as settings:
            settings.objects.first.return_value = _row(
                id=7, api_model="a/m", model_service="openrouter"
            )
            assert mod.select_chat_model("  ") is None
            settings.objects.update.assert_called_once_with(
                7, api_model=""
            )

    def test_clear_missing_row_is_noop(self) -> None:
        with _settings() as settings:
            settings.objects.first.return_value = None
            assert mod.select_chat_model("") is None
            settings.objects.update.assert_not_called()
