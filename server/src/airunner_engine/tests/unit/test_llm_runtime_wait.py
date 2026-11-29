"""Node-mode bounded waits for runtime-backed LLM calls.

Offline gate on (Local Node): a missing backend surfaces the
existing typed error promptly and a hung backend is cut off
at the node bound. Gate off (hosted): no bound, no probe —
the same doubles stream/invoke exactly as before.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Iterator
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException

from airunner_engine.api.routes import llm_runtime_wait as wait_mod
from airunner_engine.api.routes.events_rpc import _rpc_error_response
from airunner_engine.conf import settings
from airunner_engine.ipc.messages import (
    EnvelopeStatus,
    RequestEnvelope,
    ResponseEnvelope,
    StreamDelta,
)
from airunner_engine.runtimes.contracts import (
    RuntimeAction,
    RuntimeKind,
)


@pytest.fixture()
def gate(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    """Start from the hosted posture; tests opt into offline."""
    monkeypatch.delenv("AIRUNNER_OFFLINE_MODE", raising=False)
    settings.invalidate()
    yield monkeypatch
    settings.invalidate()


def _offline(gate: pytest.MonkeyPatch) -> None:
    gate.setenv("AIRUNNER_OFFLINE_MODE", "1")


def _envelope() -> RequestEnvelope:
    return RequestEnvelope(
        runtime=RuntimeKind.LLM,
        action=RuntimeAction.INVOKE,
        provider="local",
        payload={},
    )


def _delta(content: str, final: bool = False) -> StreamDelta:
    return StreamDelta(
        request_id="r", final=final, delta={"content": content}
    )


async def _read_next(
    iterator: Iterator[StreamDelta],
) -> StreamDelta:
    try:
        return next(iterator)
    except StopIteration:
        raise StopAsyncIteration from None


def _client(backend: bool, deltas: list[StreamDelta]) -> MagicMock:
    client = MagicMock()
    client.has_answering_backend.return_value = backend
    client.stream.return_value = iter(deltas)
    return client


@pytest.mark.asyncio
async def test_node_no_backend_stream_error_frame(
    gate: pytest.MonkeyPatch,
) -> None:
    """Offline + no backend: one typed error delta, promptly."""
    from airunner_engine.api.routes.llm_runtime_rag import (
        websocket_chunk,
    )

    _offline(gate)
    client = _client(False, [_delta("never", final=True)])
    start = time.monotonic()
    deltas = [
        d
        async for d in wait_mod.stream_bounded(
            client, _envelope(), _read_next
        )
    ]
    assert time.monotonic() - start < 2.0
    assert len(deltas) == 1
    assert deltas[0].status is EnvelopeStatus.FAILED
    assert websocket_chunk(deltas[0]) == {
        "type": "error",
        "content": "LLM runtime unavailable",
        "done": True,
    }
    client.stream.assert_not_called()


@pytest.mark.asyncio
async def test_node_backend_still_streams(
    gate: pytest.MonkeyPatch,
) -> None:
    """Offline + configured backend double: deltas pass through."""
    _offline(gate)
    client = _client(True, [_delta("a"), _delta("b", final=True)])
    deltas = [
        d
        async for d in wait_mod.stream_bounded(
            client, _envelope(), _read_next
        )
    ]
    assert [d.delta["content"] for d in deltas] == ["a", "b"]
    assert deltas[-1].final is True


@pytest.mark.asyncio
async def test_hosted_stream_has_no_probe_or_bound(
    gate: pytest.MonkeyPatch,
) -> None:
    """Gate off: even a backend-less double streams as before."""
    del gate
    client = _client(False, [_delta("ok", final=True)])
    deltas = [
        d
        async for d in wait_mod.stream_bounded(
            client, _envelope(), _read_next
        )
    ]
    assert [d.delta["content"] for d in deltas] == ["ok"]
    client.has_answering_backend.assert_not_called()


@pytest.mark.asyncio
async def test_node_hung_stream_is_bounded(
    gate: pytest.MonkeyPatch,
) -> None:
    """Offline + hung iterator: failure delta at the node bound."""
    from airunner_engine.api.routes.llm_runtime import (
        next_stream_delta,
    )

    _offline(gate)
    gate.setattr(wait_mod, "NODE_LLM_TIMEOUT_SECONDS", 0.05)

    def _hang() -> Iterator[StreamDelta]:
        time.sleep(1.0)
        yield _delta("late", final=True)

    client = _client(True, [])
    client.stream.return_value = _hang()
    start = time.monotonic()
    deltas = [
        d
        async for d in wait_mod.stream_bounded(
            client, _envelope(), next_stream_delta
        )
    ]
    assert time.monotonic() - start < 0.8
    assert len(deltas) == 1
    assert deltas[0].status is EnvelopeStatus.FAILED
    assert "taking longer" in deltas[0].metadata["error"]


@pytest.mark.asyncio
async def test_node_no_backend_invoke_503(
    gate: pytest.MonkeyPatch,
) -> None:
    """Offline + no backend: invoke raises typed 503, no call."""
    _offline(gate)
    client = _client(False, [])
    with pytest.raises(HTTPException) as caught:
        await wait_mod.invoke_bounded(client, _envelope())
    assert caught.value.status_code == 503
    assert caught.value.detail == "LLM runtime unavailable"
    client.invoke.assert_not_called()


@pytest.mark.asyncio
async def test_node_hung_invoke_bounded_504(
    gate: pytest.MonkeyPatch,
) -> None:
    """Offline + hung invoke: typed 504 at the node bound."""
    _offline(gate)
    gate.setattr(wait_mod, "NODE_LLM_TIMEOUT_SECONDS", 0.05)
    client = _client(True, [])
    client.invoke.side_effect = lambda env: time.sleep(1.0)
    start = time.monotonic()
    with pytest.raises(HTTPException) as caught:
        await wait_mod.invoke_bounded(client, _envelope())
    assert time.monotonic() - start < 0.8
    assert caught.value.status_code == 504
    assert "taking longer" in str(caught.value.detail)


@pytest.mark.asyncio
async def test_hosted_invoke_unbounded_shape(
    gate: pytest.MonkeyPatch,
) -> None:
    """Gate off: invoke returns the client envelope unchanged."""
    del gate
    client = _client(False, [])
    expected = ResponseEnvelope(
        request_id="r", status=EnvelopeStatus.SUCCEEDED,
        payload={"content": "hi"},
    )
    client.invoke.return_value = expected
    assert await wait_mod.invoke_bounded(client, _envelope()) is expected
    client.has_answering_backend.assert_not_called()


def test_rpc_error_maps_http_status_offline(
    gate: pytest.MonkeyPatch,
) -> None:
    """Node RPC: upstream 504 stays 504 with the error body."""
    _offline(gate)
    exc = HTTPException(status_code=504, detail="slow upstream")
    reply = _rpc_error_response(
        exc, logger=logging.getLogger("t"), context="c"
    )
    assert reply == {"status": 504, "body": {"error": "slow upstream"}}


def test_rpc_error_hosted_shape_unchanged(
    gate: pytest.MonkeyPatch,
) -> None:
    """Hosted RPC: the same exception still maps to bare 500."""
    del gate
    exc = HTTPException(status_code=504, detail="slow upstream")
    reply = _rpc_error_response(
        exc, logger=logging.getLogger("t"), context="c"
    )
    assert reply["status"] == 500
    assert reply["body"]["error"] == "Internal server error"
