"""Unit tests for account-scoped chat model selection."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from airunner_engine.llm import chat_model_selection as mod


def _row(**fields):
    """Return a mock ORM row with the given attributes."""
    row = MagicMock()
    for key, value in fields.items():
        setattr(row, key, value)
    return row


def _catalog_query(found: bool):
    """Return a mock OpenRouterModel.objects chain."""
    objects = MagicMock()
    chain = objects.query.return_value.filter.return_value
    chain.first.return_value = _row() if found else None
    objects.query.return_value.limit.return_value.all.return_value = (
        [_row()] if found else []
    )
    return objects


class TestListChatModels:
    def test_lists_serialized_models_with_selection(self) -> None:
        rows = [
            SimpleNamespace(model_id="a/m", display_name="A M"),
            SimpleNamespace(model_id="b/n", display_name=""),
        ]
        with patch(
            "airunner_engine.llm.openrouter_catalog.list_models",
            return_value=rows,
        ), patch(
            "airunner_engine.database.models.llm_generator_settings."
            "LLMGeneratorSettings",
        ) as settings:
            settings.objects.first.return_value = _row(
                api_model="b/n", model_service="openrouter"
            )
            result = mod.list_chat_models()
        assert result["models"] == [
            {"model_id": "a/m", "display_name": "A M"},
            {"model_id": "b/n", "display_name": "b/n"},
        ]
        assert result["selected"] == "b/n"
        assert result["default"] == mod.DEFAULT_CHAT_MODEL

    def test_empty_cache_triggers_sync(self) -> None:
        with patch(
            "airunner_engine.llm.openrouter_catalog.list_models",
            side_effect=[[], []],
        ) as listed, patch(
            "airunner_engine.llm.openrouter_catalog.sync_catalog",
        ) as synced, patch(
            "airunner_engine.database.models.llm_generator_settings."
            "LLMGeneratorSettings",
        ) as settings:
            settings.objects.first.return_value = None
            result = mod.list_chat_models()
        synced.assert_called_once_with()
        assert listed.call_count == 2
        assert result["models"] == []
        assert result["selected"] is None


class TestSelectedChatModel:
    def test_returns_saved_openrouter_pick(self) -> None:
        with patch(
            "airunner_engine.database.models.llm_generator_settings."
            "LLMGeneratorSettings",
        ) as settings:
            settings.objects.first.return_value = _row(
                api_model="a/m", model_service="openrouter"
            )
            assert mod.selected_chat_model() == "a/m"

    def test_ignores_non_openrouter_rows(self) -> None:
        with patch(
            "airunner_engine.database.models.llm_generator_settings."
            "LLMGeneratorSettings",
        ) as settings:
            settings.objects.first.return_value = _row(
                api_model="qwen", model_service="ollama"
            )
            assert mod.selected_chat_model() is None

    def test_missing_row_returns_none(self) -> None:
        with patch(
            "airunner_engine.database.models.llm_generator_settings."
            "LLMGeneratorSettings",
        ) as settings:
            settings.objects.first.return_value = None
            assert mod.selected_chat_model() is None


class TestSelectChatModel:
    def _settings(self):
        return patch(
            "airunner_engine.database.models.llm_generator_settings."
            "LLMGeneratorSettings",
        )

    def _catalog(self, found: bool):
        return patch(
            "airunner_engine.database.models.openrouter_model."
            "OpenRouterModel",
        )

    def test_unknown_model_raises(self) -> None:
        with self._catalog(False) as catalog, self._settings():
            catalog.objects = _catalog_query(False)
            with patch(
                "airunner_engine.llm.openrouter_catalog.sync_catalog",
            ):
                with pytest.raises(ValueError, match="Unknown model"):
                    mod.select_chat_model("nope/none")

    def test_updates_existing_row(self) -> None:
        with self._catalog(True) as catalog, self._settings() as settings:
            catalog.objects = _catalog_query(True)
            settings.objects.first.return_value = _row(id=7)
            with patch(
                "airunner_engine.llm.openrouter_catalog.sync_catalog",
            ):
                assert mod.select_chat_model("  a/m  ") == "a/m"
            settings.objects.update.assert_called_once_with(
                7, api_model="a/m", model_service="openrouter"
            )

    def test_creates_missing_row(self) -> None:
        with self._catalog(True) as catalog, self._settings() as settings:
            catalog.objects = _catalog_query(True)
            settings.objects.first.return_value = None
            with patch(
                "airunner_engine.llm.openrouter_catalog.sync_catalog",
            ):
                assert mod.select_chat_model("a/m") == "a/m"
            settings.objects.create.assert_called_once_with(
                api_model="a/m", model_service="openrouter"
            )


class TestResolveChatModel:
    def _catalog(self, found: bool):
        mocked = patch(
            "airunner_engine.database.models.openrouter_model."
            "OpenRouterModel",
        )
        return mocked, _catalog_query(found)

    def test_explicit_model_validated(self) -> None:
        patcher, objects = self._catalog(True)
        with patcher as catalog:
            catalog.objects = objects
            assert mod.resolve_chat_model("a/m") == "a/m"

    def test_explicit_unknown_raises_when_cache_ready(self) -> None:
        patcher, _ = self._catalog(False)
        with patcher as catalog:
            catalog.objects = _catalog_query(False)
            # Non-empty cache missing the id: verifiably unknown.
            (catalog.objects.query.return_value.limit.return_value
             .all.return_value) = [_row()]
            with pytest.raises(ValueError, match="Unknown model"):
                mod.resolve_chat_model("nope/none")

    def test_saved_selection_used_when_no_explicit(self) -> None:
        with patch(
            "airunner_engine.database.models.llm_generator_settings."
            "LLMGeneratorSettings",
        ) as settings:
            settings.objects.first.return_value = _row(
                api_model="a/m", model_service="openrouter"
            )
            assert mod.resolve_chat_model(None) == "a/m"
            assert mod.resolve_chat_model("  ") == "a/m"

    def test_none_when_nothing_selected(self) -> None:
        with patch(
            "airunner_engine.database.models.llm_generator_settings."
            "LLMGeneratorSettings",
        ) as settings:
            settings.objects.first.return_value = None
            assert mod.resolve_chat_model(None) is None
