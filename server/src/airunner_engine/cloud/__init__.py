"""Cloud package — API-based inference code for cloud deployments.

This package contains code that calls external inference APIs (OpenRouter,
Ollama, OpenAI, fal.ai, WaveSpeedAI, etc.). It does NOT depend on local
model weights, torch, diffusers, transformers, or any GPU-required library.

This package is NOT loaded in edge-only deployments.
"""

from __future__ import annotations

from airunner_engine.cloud.llm.model_builders import (
    create_muse_model,
    create_ollama_model,
    create_openai_model,
    create_openrouter_model,
)
from airunner_engine.cloud.llm.muse_adapter import MuseAdapter
from airunner_engine.cloud.llm.ollama_adapter import OllamaAdapter
from airunner_engine.cloud.llm.openai_adapter import OpenAIAdapter
from airunner_engine.cloud.llm.openrouter_adapter import (
    OpenRouterAdapter,
)
from airunner_engine.cloud.llm.provider_creation import (
    create_provider_model_from_runtime,
)
from airunner_engine.cloud.llm.providers import (
    OLLAMA_MODELS,
    OPENROUTER_MODELS,
)

__all__ = [
    "OLLAMA_MODELS",
    "OllamaAdapter",
    "OPENROUTER_MODELS",
    "MuseAdapter",
    "OpenAIAdapter",
    "OpenRouterAdapter",
    "create_muse_model",
    "create_ollama_model",
    "create_openai_model",
    "create_openrouter_model",
    "create_provider_model_from_runtime",
]
