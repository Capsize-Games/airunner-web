"""Runtime abstractions for AIRunner modality execution."""

from importlib import import_module
from typing import Any

_EXPORTS = {
    "ArtInvocationResponse": "airunner_engine.runtimes.contracts",
    "ArtInvocationRequest": "airunner_engine.runtimes.contracts",
    "ChatMessage": "airunner_engine.runtimes.contracts",
    "FasterWhisperSTTExecutor": (
        "airunner_engine.edge.stt.faster_whisper_stt_executor"
    ),
    "LLMInvocationRequest": "airunner_engine.runtimes.contracts",
    "LLMInvocationResponse": "airunner_engine.runtimes.contracts",
    "LocalFallbackArtClient": ("airunner_engine.runtimes.local_fallback"),
    "LocalFallbackLLMClient": ("airunner_engine.runtimes.local_fallback"),
    "LocalFallbackSTTClient": ("airunner_engine.runtimes.local_fallback"),
    "LocalFallbackTTSClient": ("airunner_engine.runtimes.local_fallback"),
    "MessageRole": "airunner_engine.runtimes.contracts",
    "RuntimeRegistrySTTExecutor": (
        "airunner_engine.edge.stt.runtime_registry_stt_executor"
    ),
    "build_runtime_registry": "airunner_engine.runtimes.bootstrap",
    "RuntimeAction": "airunner_engine.runtimes.contracts",
    "RuntimeClient": "airunner_engine.runtimes.base",
    "RuntimeDescriptor": "airunner_engine.runtimes.contracts",
    "RuntimeHealth": "airunner_engine.runtimes.contracts",
    "RuntimeHealthStatus": "airunner_engine.runtimes.contracts",
    "RuntimeKind": "airunner_engine.runtimes.contracts",
    "RuntimeMode": "airunner_engine.runtimes.contracts",
    "RuntimeRegistry": "airunner_engine.runtimes.registry",
    "RuntimeRoute": "airunner_engine.runtimes.registry",
    "STTInvocationRequest": "airunner_engine.runtimes.contracts",
    "STTInvocationResponse": "airunner_engine.runtimes.contracts",
    "TTSInvocationRequest": "airunner_engine.runtimes.contracts",
    "TTSInvocationResponse": "airunner_engine.runtimes.contracts",
    "TransportKind": "airunner_engine.runtimes.contracts",
    "register_local_fallback_clients": (
        "airunner_engine.runtimes.local_fallback"
    ),
}

__all__ = sorted(_EXPORTS)


def __getattr__(name: str) -> Any:
    """Resolve runtime exports lazily to avoid import-time cycles."""
    module_name = _EXPORTS.get(name)
    if module_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module = import_module(module_name)
    return getattr(module, name)


def __dir__() -> list[str]:
    """Expose the lazily exported runtime symbols for introspection."""
    return sorted(list(globals()) + list(__all__))
