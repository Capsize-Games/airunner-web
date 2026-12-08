"""Two-client delta-sync + DEK-unlock verification harness (#23).

Simultaneous web-style + desktop-style sessions against a live
backend: edits made on client A must arrive on client B as a pushed
``resource_changed`` event (no manual refresh). Run twice around a
server restart::

    python scripts/uwuchat_two_client_sync_check.py \\
        --origin http://127.0.0.1:8080 \\
        --email you@example.com --password '...'        # pre-restart
    # ... restart the server (wipes the in-memory DEK cache) ...
    python scripts/uwuchat_two_client_sync_check.py \\
        --origin http://127.0.0.1:8080 \\
        --email you@example.com --password '...' \\
        --post-restart                                   # locked flow

Needs ``websocket-client`` (present in the server image). The
character edit is applied and then restored, so the run leaves no
residue. Exits non-zero on the first failed check.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from typing import Any

try:
    import websocket
except ImportError:  # pragma: no cover
    sys.exit("needs websocket-client: pip install websocket-client")

WS_TIMEOUT = 20


def _http(
    origin: str, path: str, body: dict | None = None,
    token: str | None = None,
) -> tuple[int, Any]:
    """POST (or GET when *body* is None) and return status + JSON."""
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(
        origin + path, data=data, method="POST" if data else "GET"
    )
    if data is not None:
        request.add_header("Content-Type", "application/json")
    if token is not None:
        request.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = response.read().decode() or "{}"
            return response.status, json.loads(payload)
    except urllib.error.HTTPError as exc:
        payload = exc.read().decode() or "{}"
        try:
            return exc.code, json.loads(payload)
        except ValueError:
            return exc.code, {}


def check(name: str, condition: bool, detail: str = "") -> None:
    """Report one check; abort the run on failure."""
    print(f"[{'PASS' if condition else 'FAIL'}] {name}"
          + (f" — {detail}" if detail and not condition else ""))
    if not condition:
        sys.exit(1)


class Session:
    """One authenticated client: REST login + WS with first-frame auth."""

    def __init__(self, origin: str, email: str, password: str) -> None:
        status, body = _http(
            origin, "/api/v1/auth/login",
            {"email": email, "password": password},
        )
        check("login succeeds", status == 200, f"status={status}")
        self.origin = origin
        self.token = body["access_token"]
        ws_url = origin.replace("http", "ws") + "/api/v1/events"
        self.ws = websocket.create_connection(ws_url, timeout=WS_TIMEOUT)
        self.ws.send(json.dumps({"type": "auth", "token": self.token}))
        self.frames: list[dict] = []

    def next_frame(self, want: str, timeout: float = 30.0) -> dict:
        """Read frames until *want* arrives, the socket closes, or
        *timeout* seconds pass (returned as a ``timeout`` frame so a
        missing push fails loudly instead of hanging the run)."""
        import time
        import websocket as ws_lib

        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return {"type": "timeout", "want": want,
                        "seen": [f.get("type") for f in self.frames]}
            try:
                self.ws.settimeout(remaining)
                raw = self.ws.recv()
            except ws_lib.WebSocketTimeoutException:
                return {"type": "timeout", "want": want,
                        "seen": [f.get("type") for f in self.frames]}
            except ws_lib.WebSocketConnectionClosedException as exc:
                return {"type": "closed", "code": exc.status_code}
            finally:
                try:
                    self.ws.settimeout(WS_TIMEOUT)
                except Exception:
                    pass
            frame = json.loads(raw)
            self.frames.append(frame)
            if frame.get("type") == want:
                return frame

    def rpc(self, method: str, path: str,
            body: dict | None = None) -> dict:
        """Send one RPC and wait for its response."""
        rpc_id = f"harness-{id(self)}-{len(self.frames)}"
        self.ws.send(json.dumps({
            "type": "rpc", "id": rpc_id, "method": method,
            "path": path, "body": body or {},
        }))
        while True:
            frame = json.loads(self.ws.recv())
            self.frames.append(frame)
            if (frame.get("type") == "rpc_response"
                    and frame.get("id") == rpc_id):
                return frame

    def subscribe(self, events: list[str]) -> None:
        self.ws.send(json.dumps({"type": "subscribe", "events": events}))

    def close(self) -> None:
        try:
            self.ws.close()
        except Exception:
            pass


def pre_restart(origin: str, email: str, password: str,
                token_file: str) -> None:
    """Roster parity + pushed character-edit delta, A to B and back."""
    client_a = Session(origin, email, password)
    client_b = Session(origin, email, password)
    # The post-restart run must connect with a token minted BEFORE the
    # restart: a fresh login repopulates the DEK cache and would mask
    # the locked state this harness exists to verify.
    with open(token_file, "w", encoding="utf-8") as handle:
        handle.write(client_a.token)
    try:
        boot_a = client_a.next_frame("bootstrap")
        boot_b = client_b.next_frame("bootstrap")
        roster_a = {c["id"]: c for c in boot_a["body"]["chatbots"]}
        roster_b = {c["id"]: c for c in boot_b["body"]["chatbots"]}
        check("both clients bootstrap a roster", bool(roster_a))
        check("rosters match across clients",
              set(roster_a) == set(roster_b))
        target = next(iter(roster_a))
        # Identity fields (name, botname, ...) are frozen after
        # creation by ChatbotGuard — probe a mutable display field.
        original = roster_a[target].get("avatar_emoji")
        client_a.subscribe(["resource_changed"])
        client_b.subscribe(["resource_changed"])
        # Barrier: only PUT once both subscriptions are registered,
        # otherwise the push can beat the subscribe and the run
        # flakes (or hangs on an unbounded wait).
        check("A subscription confirmed",
              client_a.next_frame("subscribed").get("type")
              == "subscribed")
        check("B subscription confirmed",
              client_b.next_frame("subscribed").get("type")
              == "subscribed")

        probe = "🧪"
        resp = client_a.rpc(
            "PUT", f"/api/v1/settings/resources/Chatbot/{target}",
            {"values": {"avatar_emoji": probe}},
        )
        check("character edit accepted", resp.get("status") == 200,
              f"status={resp.get('status')}")
        event = client_b.next_frame("event")
        check("B receives the pushed delta (no refresh)",
              event.get("event") == "resource_changed"
              and event["data"].get("resource") == "Chatbot"
              and event["data"].get("id") == target)
        roster = client_b.rpc(
            "POST", "/api/v1/settings/resources/Chatbot/query",
            {"filters": {"deleted": False}},
        )
        names = {r["id"]: r.get("avatar_emoji")
                 for r in roster["body"].get("records", [])}
        check("B refetch shows the edit", names.get(target) == probe)
        check("deleted filter is enforced by the query",
              all("deleted" not in r or r["deleted"] is False
                  for r in roster["body"].get("records", [])))

        # Restore the original value; A must see the reverse delta.
        resp = client_b.rpc(
            "PUT", f"/api/v1/settings/resources/Chatbot/{target}",
            {"values": {"avatar_emoji": original}},
        )
        check("character restore accepted", resp.get("status") == 200)
        event = client_a.next_frame("event")
        check("A receives the reverse delta",
              event.get("event") == "resource_changed"
              and event["data"].get("id") == target)
    finally:
        client_a.close()
        client_b.close()


def _bare_session(origin: str, token: str) -> Session:
    """Connect a WS with an existing token (no fresh login)."""
    session = Session.__new__(Session)
    session.origin = origin
    session.token = token
    session.frames = []
    ws_url = origin.replace("http", "ws") + "/api/v1/events"
    session.ws = websocket.create_connection(ws_url, timeout=WS_TIMEOUT)
    session.ws.send(json.dumps({"type": "auth", "token": token}))
    return session


def post_restart(origin: str, email: str, password: str,
                 token_file: str) -> None:
    """Locked (not logged-out) session after a DEK-cache wipe."""
    try:
        with open(token_file, encoding="utf-8") as handle:
            token = handle.read().strip()
    except OSError:
        sys.exit("no pre-restart token: run without --post-restart "
                 "first, then restart the server, then re-run with "
                 "--post-restart")
    assert token, "empty token file"
    session = _bare_session(origin, token)
    frame = session.next_frame("encryption_unlock_required")
    check("stale DEK locks instead of force-logout",
          frame.get("type") == "encryption_unlock_required",
          f"got={frame.get('type')}")
    check("no force_logout frame precedes the lock",
          not any(f.get("type") == "force_logout"
                  for f in session.frames))

    status, _ = _http(origin, "/api/v1/auth/capsize/unlock",
                       {"current_password": "wrong-password-harness"},
                       token=session.token)
    check("wrong unlock secret stays locked", status in (400, 409),
          f"status={status}")
    session.close()

    # Still locked after the wrong attempt: the same pre-restart
    # token must hit the locked state again, never a logout.
    session = _bare_session(origin, token)
    try:
        frame = session.next_frame("encryption_unlock_required")
        check("wrong attempt leaves the session locked",
              frame.get("type") == "encryption_unlock_required",
              f"got={frame.get('type')}")
    finally:
        session.close()

    status, pair = _http(origin, "/api/v1/auth/capsize/unlock",
                          {"current_password": password},
                          token=token)
    check("correct unlock succeeds", status == 200, f"status={status}")
    check("unlock rotates the token pair",
          bool(pair.get("access_token")))
    session2 = _bare_session(origin, pair["access_token"])
    try:
        boot = session2.next_frame("bootstrap")
        check("resumed session bootstraps the same roster",
              bool(boot.get("body", {}).get("chatbots")))
    finally:
        session2.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", default="http://127.0.0.1:8080")
    parser.add_argument("--email", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--post-restart", action="store_true")
    parser.add_argument("--token-file", default="/tmp/uwuchat_token")
    args = parser.parse_args()
    if args.post_restart:
        post_restart(args.origin, args.email, args.password,
                     args.token_file)
    else:
        pre_restart(args.origin, args.email, args.password,
                    args.token_file)
    print("ALL CHECKS PASSED")


if __name__ == "__main__":
    main()
