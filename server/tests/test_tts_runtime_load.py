"""Service-owned tests for daemon TTS runtime control."""

from __future__ import annotations

import sys
from pathlib import Path

_SERVICES_ROOT = Path(__file__).resolve().parents[1]
_PROJECT_ROOT = _SERVICES_ROOT.parent

for _path in (_PROJECT_ROOT / "services" / "src",):
    _path_str = str(_path)
    if _path_str not in sys.path:
        sys.path.append(_path_str)


from airunner_engine.contract_enums import ModelService, ModelStatus
from airunner_engine.ipc.messages import RequestEnvelope
from airunner_engine.runtimes.contracts import (
    RuntimeAction,
    RuntimeKind,
    RuntimeMode,
)
from airunner_engine.runtimes.local_fallback import (
    LocalFallbackTTSClient,
)
from airunner_engine.runtimes.registry import (
    RuntimeRegistry,
    RuntimeRoute,
)


class _FakeTTSWorker:
    """Minimal daemon TTS worker used by the daemon route test."""

    def __init__(self) -> None:
        self.load_calls = 0
        self.unload_calls = 0
        self._status = ModelStatus.UNLOADED

    def _load_tts(self) -> None:
        """Simulate one successful TTS load."""
        self.load_calls += 1
        self._status = ModelStatus.LOADED

    def _unload_tts(self) -> None:
        """Simulate one successful TTS unload."""
        self.unload_calls += 1
        self._status = ModelStatus.UNLOADED

    def _current_tts_status(self) -> ModelStatus:
        """Return the current fake TTS model status."""
        return self._status


class _FakeWorkerManager:
    """Expose the TTS worker through the real daemon lookup shape."""

    def __init__(self, worker: _FakeTTSWorker) -> None:
        self.tts_generator_worker = worker


class _FakeSignalSource:
    """Provide the minimal signal source surface for local fallback TTS."""

    def __init__(self, worker: _FakeTTSWorker) -> None:
        self._worker_manager = _FakeWorkerManager(worker)

    def emit_signal(self, _code, _data=None) -> None:
        """Ignore signal emissions during the daemon API test."""


def _runtime_registry(worker: _FakeTTSWorker) -> RuntimeRegistry:
    """Return one registry that exposes only the local fallback TTS route."""
    registry = RuntimeRegistry()
    client = LocalFallbackTTSClient(signal_source=_FakeSignalSource(worker))
    registry.register(
        RuntimeRoute(RuntimeKind.TTS, provider=ModelService.LOCAL.value),
        client,
    )
    registry.register(
        RuntimeRoute(
            RuntimeKind.TTS,
            provider=ModelService.LOCAL.value,
            deployment_mode=RuntimeMode.LOCAL_FALLBACK.value,
        ),
        client,
    )
    return registry


def test_tts_load_reaches_the_daemon_worker() -> None:
    """LOAD_MODEL on the TTS route calls the daemon worker's loader.

    This used to POST ``/api/v1/daemon/runtimes/tts/load``. That REST
    endpoint no longer exists: ``api/routes/daemon.py`` records that
    runtime control moved wholesale onto the WebSocket RPC channel at
    ``/api/v1/events``, so the route returned 404 and the test was
    protecting a removed API rather than the behaviour it names.

    Asserted against the registry dispatch instead, which is what both
    transports call into — so the check survives the next transport
    change as well.
    """
    worker = _FakeTTSWorker()
    registry = _runtime_registry(worker)
    client = registry.resolve(
        RuntimeKind.TTS,
        ModelService.LOCAL.value,
        RuntimeMode.LOCAL_FALLBACK.value,
    )

    # RuntimeAction.STATUS is deliberately not asserted here: it answers
    # from the health provider rather than the worker, so it reports
    # "unknown" against this double. Whether that is intended is a
    # separate question from whether load reaches the worker.

    loaded = client.invoke(
        RequestEnvelope(
            runtime=RuntimeKind.TTS,
            action=RuntimeAction.LOAD_MODEL,
            request_id="tts-load",
        )
    )
    assert worker.load_calls == 1
    assert loaded.metadata["model_status"] == ModelStatus.LOADED.value

    unloaded = client.invoke(
        RequestEnvelope(
            runtime=RuntimeKind.TTS,
            action=RuntimeAction.UNLOAD_MODEL,
            request_id="tts-unload",
        )
    )
    assert worker.unload_calls == 1
    assert unloaded.metadata["model_status"] == ModelStatus.UNLOADED.value
