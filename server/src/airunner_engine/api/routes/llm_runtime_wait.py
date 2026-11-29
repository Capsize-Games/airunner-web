"""Local Node bounded waits for runtime-backed LLM calls.

Hosted behaviour is unchanged: every bound here applies only
while the offline master gate (``AIRUNNER_OFFLINE_MODE``) is
engaged, which is the Local Node posture. On a node with no
answering LLM backend, calls fail with the existing typed
surfaces instead of silently waiting out the runtime
client's own long timeout: streams yield one terminal
``FAILED`` delta (rendered as the existing
``{"type": "error", ...}`` websocket frame) and invocations
raise ``HTTPException`` 503/504.
"""

from __future__ import annotations

import asyncio
from collections.abc import (
    AsyncIterator,
    Awaitable,
    Callable,
    Iterator,
)

from fastapi import HTTPException

from airunner_engine.conf.env_flags import is_offline_mode
from airunner_engine.ipc.messages import (
    EnvelopeStatus,
    RequestEnvelope,
    ResponseEnvelope,
    StreamDelta,
)
from airunner_engine.runtimes.base import RuntimeClient

NODE_LLM_TIMEOUT_SECONDS = 30.0
LLM_UNAVAILABLE_DETAIL = "LLM runtime unavailable"
LLM_TIMEOUT_DETAIL = (
    "Response is taking longer than expected — "
    "the reply may still appear shortly. "
    "Please wait a moment before retrying."
)

NextDelta = Callable[[Iterator[StreamDelta]], Awaitable[StreamDelta]]


def node_llm_timeout() -> float | None:
    """Return the node LLM wait bound, or None when hosted."""
    if is_offline_mode():
        return NODE_LLM_TIMEOUT_SECONDS
    return None


def client_has_backend(client: RuntimeClient) -> bool:
    """Return whether *client* reports an answering backend.

    Clients that do not expose the probe are assumed to be
    configured; the bounded wait still applies on a node.
    """
    probe = getattr(client, "has_answering_backend", None)
    if not callable(probe):
        return True
    return bool(probe())


def _failure_delta(request_id: str, message: str) -> StreamDelta:
    """Build one terminal failed stream delta carrying *message*."""
    return StreamDelta(
        request_id=request_id,
        final=True,
        status=EnvelopeStatus.FAILED,
        metadata={"error": message},
    )


async def invoke_bounded(
    client: RuntimeClient, envelope: RequestEnvelope
) -> ResponseEnvelope:
    """Invoke *client*, bounded to the node wait when offline."""
    timeout = node_llm_timeout()
    if timeout is None:
        return await asyncio.to_thread(client.invoke, envelope)
    if not client_has_backend(client):
        raise HTTPException(
            status_code=503, detail=LLM_UNAVAILABLE_DETAIL
        )
    try:
        pending = asyncio.to_thread(client.invoke, envelope)
        return await asyncio.wait_for(pending, timeout)
    except TimeoutError as exc:
        raise HTTPException(
            status_code=504, detail=LLM_TIMEOUT_DETAIL
        ) from exc


async def _next_bounded(
    next_delta: NextDelta,
    iterator: Iterator[StreamDelta],
    timeout: float | None,
) -> StreamDelta:
    """Read one stream delta, bounded when *timeout* is set."""
    if timeout is None:
        return await next_delta(iterator)
    return await asyncio.wait_for(next_delta(iterator), timeout)


async def stream_bounded(
    client: RuntimeClient,
    envelope: RequestEnvelope,
    next_delta: NextDelta,
) -> AsyncIterator[StreamDelta]:
    """Yield *client*'s deltas, bounded per delta when offline."""
    timeout = node_llm_timeout()
    if timeout is not None and not client_has_backend(client):
        yield _failure_delta(
            envelope.request_id, LLM_UNAVAILABLE_DETAIL
        )
        return
    iterator = iter(client.stream(envelope))
    while True:
        try:
            delta = await _next_bounded(next_delta, iterator, timeout)
        except StopAsyncIteration:
            return
        except TimeoutError:
            yield _failure_delta(envelope.request_id, LLM_TIMEOUT_DETAIL)
            return
        yield delta


__all__ = [
    "LLM_TIMEOUT_DETAIL",
    "LLM_UNAVAILABLE_DETAIL",
    "NODE_LLM_TIMEOUT_SECONDS",
    "NextDelta",
    "client_has_backend",
    "invoke_bounded",
    "node_llm_timeout",
    "stream_bounded",
]
