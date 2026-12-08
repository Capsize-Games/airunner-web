// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import type { SignedNostrEvent } from "./nostrIdentity";
import {
  fetchAuthorNotes,
  publishEventToRelay,
  publishEventToRelays,
  validateRelayUrl,
} from "./nostrRelay";

const HEX = "3bf0c63fcb93463407af97a5e5ee64fa883d107ef9e558472c4eb9aaaefa459d";

function makeNote(idChar: string, createdAt: number, content: string, pubkey = HEX): SignedNostrEvent {
  return {
    id: idChar.repeat(64),
    pubkey,
    created_at: createdAt,
    kind: 1,
    tags: [],
    content,
    sig: "c".repeat(128),
  };
}

class FakeWebSocket {
  static behaviors: Record<string, (ws: FakeWebSocket, sent: unknown[]) => void> = {};
  private listeners: Record<string, Array<(evt: unknown) => void>> = {};
  url: string;
  closed = false;

  constructor(url: string) {
    this.url = url;
    setTimeout(() => this.emit("open", {}), 0);
  }

  addEventListener(type: string, cb: (evt: unknown) => void) {
    this.listeners[type] = this.listeners[type] || [];
    this.listeners[type].push(cb);
  }

  send(raw: string) {
    const parsed = JSON.parse(raw) as unknown[];
    FakeWebSocket.behaviors[this.url]?.(this, parsed);
  }

  close() {
    this.closed = true;
  }

  emit(type: string, evt: unknown) {
    for (const cb of this.listeners[type] || []) cb(evt);
  }
}

describe("nostrRelay", () => {
  afterEach(() => {
    FakeWebSocket.behaviors = {};
    vi.unstubAllGlobals();
  });

  it("happy/bad: validates wss:// and loopback ws:// relay URLs and rejects unsafe schemes", () => {
    expect(validateRelayUrl("wss://relay.damus.io/")).toBe("wss://relay.damus.io");
    expect(validateRelayUrl("ws://127.0.0.1:7777")).toBe("ws://127.0.0.1:7777");
    expect(validateRelayUrl("ws://localhost:8080")).toBe("ws://localhost:8080");

    expect(() => validateRelayUrl("")).toThrow();
    expect(() => validateRelayUrl("ws://remote.example.com")).toThrow();
    expect(() => validateRelayUrl("javascript:alert(1)")).toThrow();
    expect(() => validateRelayUrl("wss://user:pass@relay.example.com")).toThrow();
    expect(() => validateRelayUrl("not-a-url")).toThrow();
  });

  it("happy/sad: publishes NIP-01 EVENT and handles OK true, OK false, and timeouts", async () => {
    vi.stubGlobal("WebSocket", FakeWebSocket);
    const note = makeNote("a", 1000, "hi");

    FakeWebSocket.behaviors["wss://relay.one"] = (ws, msg) => {
      if (msg[0] === "EVENT") ws.emit("message", { data: JSON.stringify(["OK", note.id, true, ""]) });
    };
    FakeWebSocket.behaviors["wss://relay.two"] = (ws, msg) => {
      if (msg[0] === "EVENT") ws.emit("message", { data: JSON.stringify(["OK", note.id, false, "blocked"]) });
    };
    FakeWebSocket.behaviors["wss://relay.slow"] = () => {};

    expect(await publishEventToRelay("wss://relay.one", note, 200)).toEqual({
      relay: "wss://relay.one",
      ok: true,
      message: "",
    });
    const results = await publishEventToRelays(
      ["wss://relay.one", "wss://relay.two", "wss://relay.slow"],
      note,
      50,
    );
    expect(results).toEqual([
      { relay: "wss://relay.one", ok: true, message: "" },
      { relay: "wss://relay.two", ok: false, message: "blocked" },
      { relay: "wss://relay.slow", ok: false, message: "Relay timed out." },
    ]);
    await expect(publishEventToRelays([], note)).rejects.toThrow(/relay/i);
  });

  it("happy/bad: fetches author notes, deduplicates, sorts newest-first, and drops spoofed events", async () => {
    vi.stubGlobal("WebSocket", FakeWebSocket);
    const n1 = makeNote("1", 100, "older");
    const n2 = makeNote("2", 200, "newer");
    const spoofedAuthor = makeNote("3", 300, "spoof", "f".repeat(64));
    const wrongKind = { ...makeNote("4", 400, "dm"), kind: 4 };

    FakeWebSocket.behaviors["wss://r1.example"] = (ws, msg) => {
      if (msg[0] === "REQ") {
        const subId = msg[1] as string;
        ws.emit("message", { data: JSON.stringify(["EVENT", subId, n1]) });
        ws.emit("message", { data: JSON.stringify(["EVENT", subId, spoofedAuthor]) });
        ws.emit("message", { data: JSON.stringify(["EVENT", subId, wrongKind]) });
        ws.emit("message", { data: JSON.stringify(["EOSE", subId]) });
      }
    };
    FakeWebSocket.behaviors["wss://r2.example"] = (ws, msg) => {
      if (msg[0] === "REQ") {
        const subId = msg[1] as string;
        ws.emit("message", { data: JSON.stringify(["EVENT", subId, n1]) });
        ws.emit("message", { data: JSON.stringify(["EVENT", subId, n2]) });
        ws.emit("message", { data: JSON.stringify(["EOSE", subId]) });
      }
    };

    const notes = await fetchAuthorNotes(["wss://r1.example", "wss://r2.example"], HEX, 10, 200);
    expect(notes.map((n) => n.id)).toEqual([n2.id, n1.id]);
    await expect(fetchAuthorNotes(["wss://r1.example"], "nsec1bad", 10)).rejects.toThrow();
  });
});
