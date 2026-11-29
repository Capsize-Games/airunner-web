"""DirectLLMClient against a real stub OpenAI-compat server.

The stub (tests/llm_stub_server.py) is a real HTTP server
on loopback speaking the OpenAI ``/chat/completions`` JSON
+ SSE shapes LangChain's ChatOpenAI consumes. The
user-keyed OpenRouter path is proven exactly this way too
— same protocol, stub base URL; no real OpenRouter key
exists in this suite.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from types import SimpleNamespace

import pytest

from airunner_engine.conf import settings
from airunner_engine.downloads import policy
from airunner_engine.ipc.messages import (
    EnvelopeStatus,
    RequestEnvelope,
)
from airunner_engine.runtimes import direct_llm_helpers as helpers
from airunner_engine.runtimes.contracts import (
    RuntimeAction,
    RuntimeKind,
)
from airunner_engine.runtimes.direct_llm_client import (
    DirectLLMClient,
)
from airunner_engine.tests.llm_stub_server import start_stub


@pytest.fixture()
def stub() -> Iterator[SimpleNamespace]:
    """Run the stub server on an ephemeral loopback port."""
    started = start_stub()
    yield started
    started.server.shutdown()


@pytest.fixture()
def env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    """Hosted-posture env + default-true consent for builders."""
    for name in (
        "AIRUNNER_OFFLINE_MODE",
        "OPENROUTER_API_KEY",
        "OPENAI_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(
        policy,
        "get_bool_setting",
        lambda name, default: default,
    )
    monkeypatch.setattr(
        helpers, "db_setting_value", lambda column: ""
    )
    monkeypatch.setattr(
        "airunner_engine.runtimes.direct_llm_client"
        ".db_setting_value",
        lambda column: "",
    )
    settings.invalidate()
    yield monkeypatch
    settings.invalidate()


def _envelope(content: str, stream: bool = False) -> RequestEnvelope:
    """Build one LLM invoke envelope with a user message."""
    return RequestEnvelope(
        runtime=RuntimeKind.LLM,
        action=RuntimeAction.INVOKE,
        provider="local",
        stream=stream,
        payload={
            "messages": [{"role": "user", "content": content}],
            "max_tokens": 64,
        },
    )


def _client(stub: SimpleNamespace, **kw: str) -> DirectLLMClient:
    """Build a direct client pointed at the stub server."""
    return DirectLLMClient(
        provider=kw.get("provider", "openai"),
        model=kw.get("model", "stub-model"),
        base_url=kw.get("base_url", stub.base_url),
        api_key=kw.get("api_key", "sk-stub-fake"),
    )


def test_invoke_returns_stub_content_and_usage(
    stub: SimpleNamespace, env: pytest.MonkeyPatch
) -> None:
    """Invoke: real HTTP round trip, content + usage back."""
    del env
    response = _client(stub).invoke(_envelope("hello stub"))
    assert response.status is EnvelopeStatus.SUCCEEDED
    assert response.payload["content"] == "stub reply"
    assert response.metadata["total_tokens"] == 5
    assert stub.server.auth_headers[-1] == "Bearer sk-stub-fake"


def test_stream_yields_chunks_then_final(
    stub: SimpleNamespace, env: pytest.MonkeyPatch
) -> None:
    """Stream: SSE chunks become deltas ending in a final."""
    del env
    deltas = list(_client(stub).stream(_envelope("hi", True)))
    text = "".join(d.delta.get("content", "") for d in deltas)
    assert text == "stub reply"
    assert deltas[-1].final is True
    assert all(d.status is not EnvelopeStatus.FAILED for d in deltas)


def test_offline_public_without_key_never_calls_out(
    env: pytest.MonkeyPatch,
) -> None:
    """Gate on + public URL + no user key: typed failure."""
    env.setenv("AIRUNNER_OFFLINE_MODE", "1")
    client = DirectLLMClient(
        provider="openai",
        model="stub-model",
        base_url="https://api.example.com/v1",
    )
    assert client.has_answering_backend() is False
    response = client.invoke(_envelope("hello"))
    assert response.status is EnvelopeStatus.FAILED


def test_character_json_round_trip(
    stub: SimpleNamespace, env: pytest.MonkeyPatch
) -> None:
    """Stateless character prompts get parseable JSON back."""
    del env
    prompt = "Generate a JSON object with name fields"
    response = _client(stub).invoke(_envelope(prompt))
    data = json.loads(response.payload["content"])
    assert data["name"] == "Stubby"
    assert data["greeting"] == "hello from the stub"


def test_openrouter_byok_against_stub_protocol(
    stub: SimpleNamespace, env: pytest.MonkeyPatch
) -> None:
    """BYOK path: OpenRouter provider, user key, stub base.

    This proves key plumbing + the shared OpenAI protocol
    against the stub — not a live OpenRouter call.
    """
    del env
    client = _client(stub, provider="openrouter", model="vendor/x")
    response = client.invoke(_envelope("hello router"))
    assert response.status is EnvelopeStatus.SUCCEEDED
    assert response.payload["content"] == "stub reply"
    assert stub.server.auth_headers[-1] == "Bearer sk-stub-fake"


def test_backend_probe_matrix_offline(
    stub: SimpleNamespace, env: pytest.MonkeyPatch
) -> None:
    """Probe: loopback ok keyless; public needs a user key."""
    env.setenv("AIRUNNER_OFFLINE_MODE", "1")
    assert _client(stub, api_key="").has_answering_backend()
    public = _client(
        stub, provider="openrouter", base_url="", api_key=""
    )
    assert public.has_answering_backend() is False
    keyed = _client(
        stub, provider="openrouter", base_url="", api_key="sk-u"
    )
    assert keyed.has_answering_backend() is True


def test_dead_endpoint_fails_typed(
    stub: SimpleNamespace, env: pytest.MonkeyPatch
) -> None:
    """Unreachable backend: FAILED envelope / terminal delta."""
    del env
    client = _client(stub, base_url="http://127.0.0.1:9/v1")
    response = client.invoke(_envelope("anyone there"))
    assert response.status is EnvelopeStatus.FAILED
    assert response.error is not None
    assert response.error.code == "llm_backend_error"
    deltas = list(client.stream(_envelope("anyone", True)))
    assert deltas[-1].status is EnvelopeStatus.FAILED
    assert deltas[-1].final is True
