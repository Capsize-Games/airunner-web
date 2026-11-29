"""Meta Muse API adapter implementing the shared LLMInferenceInterface."""

from __future__ import annotations

from typing import Any, Iterator

from airunner_engine.shared.interfaces.llm_interface import (
    LLMInferenceInterface,
)


class MuseAdapter(LLMInferenceInterface):
    """LLM inference via the Meta Muse API.

    Uses LangChain's ``ChatOpenAI`` against the OpenAI-compatible
    ``https://api.meta.ai/v1`` endpoint. Requires ``META_API_KEY``
    environment variable (the dev.meta.ai MODEL_API_KEY).
    """

    def __init__(
        self,
        model_name: str = "muse-spark-1.3",
        *,
        api_key: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 500,
    ) -> None:
        import os

        self._model_name = model_name
        self._api_key = api_key or os.environ.get("META_API_KEY", "")
        self._temperature = temperature
        self._max_tokens = max_tokens
        self._model: Any = None
        self._cancelled = False

    # ------------------------------------------------------------------
    # LLMInferenceInterface
    # ------------------------------------------------------------------

    def generate(
        self,
        messages: list[dict[str, str]],
        **kwargs: Any,
    ) -> str:
        model = self._model or self._build_model()
        response = model.invoke(messages, **kwargs)
        return str(response.content)

    def stream(
        self,
        messages: list[dict[str, str]],
        **kwargs: Any,
    ) -> Iterator[str]:
        model = self._model or self._build_model()
        self._cancelled = False
        for chunk in model.stream(messages, **kwargs):
            if self._cancelled:
                break
            content = getattr(chunk, "content", None)
            if content:
                yield str(content)

    def cancel(self) -> None:
        self._cancelled = True

    @property
    def is_loaded(self) -> bool:
        return True  # API backends are always "loaded"

    def load_model(self) -> None:
        self._build_model()

    def unload_model(self) -> None:
        self._model = None

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _build_model(self) -> Any:
        from airunner_engine.cloud.llm.model_builders import (
            create_muse_model,
        )

        self._model = create_muse_model(
            api_key=self._api_key,
            model_name=self._model_name,
            temperature=self._temperature,
            max_tokens=self._max_tokens,
        )
        return self._model
