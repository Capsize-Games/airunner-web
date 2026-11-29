"""Direct provider-backed LLM runtime client.

Used where no signal worker answers (the Local Node): the
same provider selection the cloud worker applies —
``LLMSettings`` flags plus the persisted
``LLMGeneratorSettings`` api_key/api_base_url row, built by
``ChatModelFactory`` (see direct_llm_helpers) — invoked
directly instead of through the legacy signal path. Hosted
deployments never construct this client; the node registers
it only behind the offline gate when a backend is
user-configured.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from typing import Any

from airunner_engine.contract_enums import ModelService
from airunner_engine.ipc.messages import (
    EnvelopeStatus,
    RequestEnvelope,
    ResponseEnvelope,
    StreamDelta,
)
from airunner_engine.runtimes.base import RuntimeClient
from airunner_engine.runtimes.contracts import (
    LLMInvocationRequest,
    RuntimeAction,
    RuntimeDescriptor,
    RuntimeHealth,
    RuntimeHealthStatus,
    RuntimeKind,
    RuntimeMode,
    TransportKind,
)
from airunner_engine.runtimes.direct_llm_helpers import (
    VENDOR_BASE,
    build_llm_settings,
    content_text,
    db_setting_value,
    env_key,
    failure_envelope,
    known_provider,
    langchain_messages,
    service_key,
    usage_metadata,
)
from airunner_engine.runtimes.local_fallback._llm_client_helpers import (
    failure_delta,
)

logger = logging.getLogger(__name__)


class DirectLLMClient(RuntimeClient):
    """Answer LLM envelopes via the factory-built chat model."""

    def __init__(
        self,
        provider: str,
        model: str,
        base_url: str = "",
        api_key: str = "",
    ) -> None:
        """Bind one user-configured backend (no network yet)."""
        self._provider = provider
        self._model = model
        self._base_url = base_url.strip()
        self._api_key = api_key
        self.descriptor = RuntimeDescriptor(
            runtime=RuntimeKind.LLM,
            provider=ModelService.LOCAL.value,
            mode=RuntimeMode.IN_PROCESS,
            transport=TransportKind.HTTP,
            endpoint=self._endpoint(),
            supports_streaming=True,
            allows_model_control=False,
        )

    @property
    def provider(self) -> str:
        """Return the configured provider name."""
        return self._provider

    @property
    def model(self) -> str:
        """Return the configured model name."""
        return self._model

    def _endpoint(self) -> str:
        """Return the effective endpoint base URL (key-free)."""
        return self._base_url or VENDOR_BASE.get(self._provider, "")

    def _effective_key(self) -> str:
        """Return configured/env/persisted key in that order."""
        return (
            self._api_key
            or env_key(self._provider)
            or db_setting_value("api_key")
        )

    def has_answering_backend(self) -> bool:
        """Return whether the configured backend may answer.

        Configuration plus the offline endpoint gate decide;
        no network probe is made (the bounded node wait
        covers an endpoint that then hangs).
        """
        if not known_provider(self._provider) or not self._model:
            return False
        from airunner_engine.downloads.policy import (
            llm_endpoint_allowed,
            llm_service_allowed,
        )

        if self._provider == ModelService.OLLAMA.value:
            return llm_endpoint_allowed(self._endpoint())
        key = self._effective_key()
        allowed = llm_service_allowed(
            service_key(self._provider), self._endpoint(), key or None
        )
        keyless_local = bool(self._base_url) and llm_endpoint_allowed(
            self._base_url
        )
        return allowed and bool(key or keyless_local)

    def healthcheck(self) -> RuntimeHealth:
        """Return ready when a backend is configured+allowed."""
        ready = self.has_answering_backend()
        status = RuntimeHealthStatus.READY if ready else (
            RuntimeHealthStatus.UNKNOWN
        )
        return RuntimeHealth(
            descriptor=self.descriptor,
            status=status,
            details=self._provider,
            metadata={"model": self._model},
        )

    def _chat_model(self, invocation: LLMInvocationRequest) -> Any:
        """Create the factory chat model for one invocation."""
        from airunner_engine.llm.adapters import ChatModelFactory

        settings = build_llm_settings(
            self._provider,
            invocation.model or self._model,
            self._api_key or env_key(self._provider),
            self._base_url,
        )
        model = ChatModelFactory.create_from_settings(
            llm_settings=settings,
            max_tokens_override=invocation.max_tokens,
        )
        if hasattr(model, "temperature"):
            model.temperature = invocation.temperature
        return model

    def _validate(
        self, request: RequestEnvelope
    ) -> LLMInvocationRequest:
        """Validate one envelope for this client."""
        if request.runtime is not RuntimeKind.LLM:
            raise ValueError("DirectLLMClient only supports LLM")
        return LLMInvocationRequest.model_validate(request.payload)

    def _require_backend(self) -> None:
        """Raise when the configured backend may not answer.

        Defense in depth: routes pre-check, but a direct
        invoke/stream must never reach an endpoint the gate
        refuses (e.g. a public URL with no user key).
        """
        if not self.has_answering_backend():
            raise RuntimeError("LLM backend unavailable")

    def invoke(self, request: RequestEnvelope) -> ResponseEnvelope:
        """Run one non-streaming completion on the backend."""
        if request.action is not RuntimeAction.INVOKE:
            return self._control_response(request.request_id)
        try:
            self._require_backend()
            invocation = self._validate(request)
            result = self._chat_model(invocation).invoke(
                langchain_messages(invocation)
            )
        except Exception as exc:
            return self._failure(request.request_id, exc)
        return ResponseEnvelope(
            request_id=request.request_id,
            status=EnvelopeStatus.SUCCEEDED,
            payload={"content": content_text(result.content)},
            metadata=usage_metadata(result),
        )

    def stream(
        self, request: RequestEnvelope
    ) -> Iterable[StreamDelta]:
        """Yield one delta per backend chunk, then a final."""
        try:
            self._require_backend()
            invocation = self._validate(request)
            model = self._chat_model(invocation)
            sequence = 0
            for chunk in model.stream(langchain_messages(invocation)):
                yield StreamDelta(
                    request_id=request.request_id,
                    sequence=sequence,
                    delta={"content": content_text(chunk.content)},
                )
                sequence += 1
            yield StreamDelta(
                request_id=request.request_id,
                sequence=sequence,
                delta={"content": ""},
                final=True,
            )
        except Exception as exc:
            logger.warning(
                "Node LLM stream failed (%s)", type(exc).__name__
            )
            yield failure_delta(
                request.request_id, "LLM backend request failed"
            )

    def cancel(self, request_id: str) -> ResponseEnvelope:
        """Best-effort cancel: in-flight HTTP is abandoned."""
        return ResponseEnvelope(
            request_id=request_id,
            status=EnvelopeStatus.CANCELLED,
            metadata={"best_effort": True},
        )

    def _control_response(self, request_id: str) -> ResponseEnvelope:
        """Answer status/load/unload for a remote backend."""
        return ResponseEnvelope(
            request_id=request_id,
            status=EnvelopeStatus.SUCCEEDED,
            payload={"status": self.healthcheck().status.value},
        )

    @staticmethod
    def _failure(request_id: str, exc: Exception) -> ResponseEnvelope:
        """Build a typed failure envelope (no secrets logged)."""
        logger.warning("Node LLM invoke failed (%s)", type(exc).__name__)
        return failure_envelope(request_id)


__all__ = ["DirectLLMClient"]
