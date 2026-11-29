"""Functional tests for the art daemon WebSocket endpoint.

These test the WS protocol layer — connection, message parsing, error
handling, and disconnect behavior.  Runtime-dependent handlers (generate,
health, etc.) require the full runtime stack and are tested separately
in the WebSocket transport integration tests.
"""

import asyncio
import json
import subprocess
import socket
import tempfile
import sys
import time
from pathlib import Path

import pytest
import websockets.asyncio.client as ws_client

WS_PATH = "/api/v1/art/daemon/ws"
TEST_HOST = "127.0.0.1"

#: The child imports the whole airunner_engine stack (torch included)
#: before uvicorn binds, which takes well over the 5s this used to
#: allow — so every test in this module errored at the fixture with
#: "Server failed to start", a message that also threw away the child's
#: stderr and left the cause unexplained.
_STARTUP_TIMEOUT = 60


def _server_script(port: int) -> str:
    """Run the protocol fixture with its existing synthetic identity."""
    return f"""
import uvicorn
from fastapi import FastAPI
import airunner_engine.api.ws_tenant as tenant
# Protocol tests use a synthetic tenant; auth has separate regression tests.
tenant.resolve_ws_tenant = lambda ws: ("tenant_arttest", 1)
from airunner_engine.api.routes.art_daemon_ws import router
app = FastAPI()
app.include_router(router, prefix="/api/v1/art")
uvicorn.run(app, host="127.0.0.1", port={port}, log_level="error")
"""


def _start_test_server(port: int, log):
    """Write child output to a file so error logs cannot fill a pipe."""
    env = {
        **__import__("os").environ,
        "AIRUNNER_BASE_PATH": str(Path(__file__).parent.parent.parent.parent),
        "AIRUNNER_LOG_LEVEL": "ERROR",
    }
    return subprocess.Popen(
        [sys.executable, "-c", _server_script(port)],
        env=env, stdout=log, stderr=subprocess.STDOUT, text=True,
    )


def _wait_for_server(process, port: int, log) -> None:
    """Wait for readiness and retain bounded diagnostics on failure."""
    import urllib.request

    deadline = time.monotonic() + _STARTUP_TIMEOUT
    while process.poll() is None and time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/openapi.json", timeout=1,
            ) as response:
                if response.status == 200:
                    return
        except Exception:
            time.sleep(0.1)
    log.seek(0)
    pytest.fail(f"Server startup failed: {log.read()[-2000:]}")


def _stop_test_server(process) -> None:
    """Reap the child even when a test or startup check fails."""
    process.terminate()
    try:
        process.wait(timeout=3)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=3)


@pytest.fixture(scope="module")
def test_server():
    """Give concurrent CI jobs separate ports and nonblocking log capture."""
    with socket.socket() as reserved:
        reserved.bind((TEST_HOST, 0))
        port = reserved.getsockname()[1]
    with tempfile.TemporaryFile(mode="w+t") as log:
        process = _start_test_server(port, log)
        try:
            _wait_for_server(process, port, log)
            yield port
        finally:
            _stop_test_server(process)


async def _connect(port: int):
    """Connect to the test server's daemon WS."""
    url = f"ws://{TEST_HOST}:{port}{WS_PATH}"
    return await ws_client.connect(url)


# ── Protocol tests ───────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_ws_connect_and_close(test_server: int):
    """Connection is accepted and closed cleanly."""
    ws = await _connect(test_server)
    await ws.close()
    assert ws.state.name in ("CLOSED", "CLOSING")


@pytest.mark.asyncio
async def test_ws_invalid_json_returns_error(test_server: int):
    """Non-JSON payload returns an error frame."""
    ws = await _connect(test_server)

    await ws.send("not json{{{")
    response = await asyncio.wait_for(ws.recv(), timeout=5)
    data = json.loads(response)
    assert data["type"] == "error"
    assert "Invalid JSON" in data["error"]
    await ws.close()


@pytest.mark.asyncio
async def test_ws_unknown_action_returns_error(test_server: int):
    """Unknown actions get a failed response."""
    ws = await _connect(test_server)

    msg = {"request_id": "test-unknown", "action": "nonexistent"}
    await ws.send(json.dumps(msg))

    response = await asyncio.wait_for(ws.recv(), timeout=5)
    data = json.loads(response)
    assert data["request_id"] == "test-unknown"
    assert data["status"] == "failed"
    assert "Unknown action" in data["error"]
    await ws.close()


@pytest.mark.asyncio
async def test_ws_health_action_receives_response(test_server: int):
    """The 'health' action returns a response (even if runtime is
    unavailable)."""
    ws = await _connect(test_server)

    msg = {"request_id": "test-health", "action": "health"}
    await ws.send(json.dumps(msg))

    response = await asyncio.wait_for(ws.recv(), timeout=5)
    data = json.loads(response)
    assert data["request_id"] == "test-health"
    assert data["type"] in ("response", "error")
    await ws.close()


@pytest.mark.asyncio
async def test_ws_health_missing_request_id(test_server: int):
    """Missing request_id is handled gracefully."""
    ws = await _connect(test_server)

    msg = {"action": "health"}
    await ws.send(json.dumps(msg))

    response = await asyncio.wait_for(ws.recv(), timeout=5)
    data = json.loads(response)
    assert data.get("type") in ("response", "error")
    await ws.close()


@pytest.mark.asyncio
async def test_ws_health_missing_action(test_server: int):
    """Missing action is handled."""
    ws = await _connect(test_server)

    msg = {"request_id": "test-no-action"}
    await ws.send(json.dumps(msg))

    response = await asyncio.wait_for(ws.recv(), timeout=5)
    data = json.loads(response)
    assert data.get("type") in ("response", "error")
    await ws.close()


@pytest.mark.asyncio
async def test_ws_multiple_requests_one_connection(test_server: int):
    """Multiple requests over one connection each receive a response."""
    ws = await _connect(test_server)

    for i in range(5):
        rid = f"test-multi-{i}"
        msg = {"request_id": rid, "action": "status"}
        await ws.send(json.dumps(msg))
        response = await asyncio.wait_for(ws.recv(), timeout=5)
        data = json.loads(response)
        assert data["request_id"] == rid

    await ws.close()


@pytest.mark.asyncio
async def test_ws_disconnect_cleanup(test_server: int):
    """Server does not crash when client disconnects without closing."""
    ws = await _connect(test_server)
    # Force close the underlying transport
    await ws.close()
    # Second connection should work fine
    ws2 = await _connect(test_server)
    msg = {"request_id": "test-reconnect", "action": "status"}
    await ws2.send(json.dumps(msg))
    response = await asyncio.wait_for(ws2.recv(), timeout=5)
    data = json.loads(response)
    assert data["request_id"] == "test-reconnect"
    await ws2.close()
