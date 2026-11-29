"""Backend-presence probes behind the node LLM bounded waits.

``SignalMediator.has_listeners`` honestly reports in-process
registrations, and ``LocalFallbackLLMClient`` counts a backend
only when a daemon is attached or a worker listens for the
local generation signal.
"""

from __future__ import annotations

from types import SimpleNamespace


def test_mediator_has_listeners() -> None:
    """The in-process mediator honestly reports registrations."""
    from airunner_engine.utils.application.signal_mediator import (
        SignalMediator,
    )

    mediator = SignalMediator()
    code = "w14-listener-probe"
    assert mediator.has_listeners(code) is False

    def _slot(data: dict) -> None:
        del data

    mediator.register(code, _slot)
    try:
        assert mediator.has_listeners(code) is True
    finally:
        mediator.unregister(code, _slot)
    assert mediator.has_listeners(code) is False


def _fallback(mediator: object, service: object) -> object:
    from airunner_engine.runtimes.local_fallback._llm_client import (
        LocalFallbackLLMClient,
    )

    client = LocalFallbackLLMClient.__new__(LocalFallbackLLMClient)
    client._mediator = mediator
    client._llm_service = service
    return client


def test_fallback_backend_probe() -> None:
    """Backend = daemon attached or a generation listener."""
    quiet = SimpleNamespace(has_listeners=lambda code: False)
    listening = SimpleNamespace(has_listeners=lambda code: True)
    no_daemon = SimpleNamespace(_daemon_client=lambda: None)
    daemon = SimpleNamespace(_daemon_client=lambda: object())
    assert _fallback(quiet, no_daemon).has_answering_backend() is False
    assert _fallback(listening, no_daemon).has_answering_backend()
    assert _fallback(quiet, daemon).has_answering_backend()
    opaque = SimpleNamespace()
    assert _fallback(opaque, no_daemon).has_answering_backend()
