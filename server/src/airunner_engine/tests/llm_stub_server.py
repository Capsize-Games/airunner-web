"""Real-HTTP stub OpenAI-compatible chat server for tests.

Speaks the ``/chat/completions`` JSON and SSE shapes
LangChain's ChatOpenAI consumes, on an ephemeral loopback
port. Character prompts (asking for a JSON object) get the
canned character JSON; everything else gets ``stub reply``.
"""

from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

CHARACTER_JSON = json.dumps(
    {
        "name": "Stubby",
        "personality": "Calm and curious.",
        "backstory": "A lighthouse keeper's friend.",
        "greeting": "hello from the stub",
    }
)
STUB_REPLY = "stub reply"


def _reply_text(body: dict) -> str:
    """Return the stub reply for one chat request body."""
    joined = " ".join(
        str(m.get("content", "")) for m in body.get("messages", [])
    )
    return CHARACTER_JSON if "JSON object" in joined else STUB_REPLY


def _chunk(model: str, content: str, finish: str | None) -> bytes:
    """Return one SSE chat-completion chunk line."""
    payload = {
        "id": "chatcmpl-stub",
        "object": "chat.completion.chunk",
        "created": 1,
        "model": model,
        "choices": [
            {
                "index": 0,
                "delta": {"content": content} if content else {},
                "finish_reason": finish,
            }
        ],
    }
    return f"data: {json.dumps(payload)}\n\n".encode()


class _StubHandler(BaseHTTPRequestHandler):
    """Serve OpenAI-shaped chat completions; record auth."""

    def log_message(self, *args: object) -> None:
        """Stay quiet during tests."""

    def do_POST(self) -> None:
        """Answer one /chat/completions request."""
        delay = float(getattr(self.server, "delay", 0.0))
        if delay:
            time.sleep(delay)
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length) or b"{}")
        self.server.auth_headers.append(
            self.headers.get("Authorization", "")
        )
        text = _reply_text(body)
        model = str(body.get("model", "stub-model"))
        if body.get("stream"):
            self._send_sse(model, text)
        else:
            self._send_json(model, text)

    def _send_sse(self, model: str, text: str) -> None:
        """Stream *text* as two SSE content chunks."""
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        mid = max(1, len(text) // 2)
        self.wfile.write(_chunk(model, text[:mid], None))
        self.wfile.write(_chunk(model, text[mid:], None))
        self.wfile.write(_chunk(model, "", "stop"))
        self.wfile.write(b"data: [DONE]\n\n")

    def _send_json(self, model: str, text: str) -> None:
        """Answer one non-streaming completion."""
        payload = {
            "id": "chatcmpl-stub",
            "object": "chat.completion",
            "created": 1,
            "model": model,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": text},
                    "finish_reason": "stop",
                }
            ],
            "usage": {
                "prompt_tokens": 3,
                "completion_tokens": 2,
                "total_tokens": 5,
            },
        }
        raw = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def start_stub() -> SimpleNamespace:
    """Start the stub; return base_url/server (caller shuts down)."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), _StubHandler)
    server.auth_headers = []
    server.delay = 0.0
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_address[1]
    return SimpleNamespace(
        base_url=f"http://127.0.0.1:{port}/v1", server=server
    )


__all__ = ["CHARACTER_JSON", "STUB_REPLY", "start_stub"]
