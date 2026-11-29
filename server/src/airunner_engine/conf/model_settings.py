"""Shared model identifiers and provider constants.

These are cross-cutting values referenced by both framework code
(``airunner_engine``) and project code, so they live under the
``airunner_engine`` import root rather than a project directory —
matching how the rest of the framework resolves imports.
"""

from airunner_engine.contract_enums import ModelService

MODEL_PROVIDERS = [
    ModelService.AIRUNNER.value,
    ModelService.LOCAL.value,
    ModelService.GROQ.value,
    ModelService.OPENROUTER.value,
]
MODEL_PROVIDER = ModelService.OPENROUTER.value
CLAUDE_HAIKU_MODEL = "anthropic/claude-haiku-4.5"
GOOGLE_GEMINI_FLASH_MODEL = "google/gemini-2.5-flash"
GOOGLE_GEMINI_FLASH_LITE_MODEL = "google/gemini-2.5-flash-lite"
QWEN_EMBEDDING_MODEL = "qwen/qwen3-embedding-8b"
META_LLAMA_INSTRUCT_MODEL = "meta-llama/llama-3.1-8b-instruct"

# OpenRouter slug — served only by Meta's native endpoint (verified
# 2026-10-04: exactly one endpoint, status 0), pinned via
# _provider_order_for_model in cloud/llm/model_builders.py.
MUSE_SPARK_CONTRIBUTOR_MODEL = "meta/muse-spark-1.3-contributor"
