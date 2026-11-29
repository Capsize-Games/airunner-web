"""Tests for memory egress policy in the rolling-memory updater."""

from unittest.mock import patch


def test_memory_blending_does_not_call_hosted_model_by_default(monkeypatch):
    from airunner_engine.llm import memory_updater as module

    monkeypatch.delenv("CAPSIZE_KNOWLEDGE_ALLOW_HOSTED_MEMORY", raising=False)
    with patch(
        "airunner_engine.cloud.llm.model_builders.create_openrouter_model",
    ) as create_model:
        assert module._blend_with_llm("old", "new", None) == ""
    create_model.assert_not_called()


def test_background_memory_resolvers_skip_when_ollama_adapter_is_missing(
    monkeypatch,
):
    from airunner_engine.tasks import knowledge_tasks

    monkeypatch.setenv("AIRUNNER_LLM_PROVIDER", "ollama")
    with patch(
        "airunner_engine.cloud.llm.model_builders.create_ollama_model",
        side_effect=ImportError("langchain_ollama is unavailable"),
    ):
        assert knowledge_tasks._resolve_extractor_chat_model() is None
        assert knowledge_tasks._resolve_interjection_chat_model() is None
