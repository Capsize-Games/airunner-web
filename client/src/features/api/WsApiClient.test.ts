// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

interface MockSocket {
  readyState: number;
  onopen: (() => void) | null;
  onmessage: ((ev: { data: string }) => void) | null;
  onclose: ((ev: { code: number }) => void) | null;
  onerror: (() => void) | null;
  send: ReturnType<typeof vi.fn>;
  close: ReturnType<typeof vi.fn>;
}

const sockets: MockSocket[] = [];
let currentTokenValue = "tok-locked";

class FakeWebSocket implements MockSocket {
  static OPEN = 1;
  static CONNECTING = 0;
  readyState = FakeWebSocket.OPEN;
  onopen: (() => void) | null = null;
  onmessage: ((ev: { data: string }) => void) | null = null;
  onclose: ((ev: { code: number }) => void) | null = null;
  onerror: (() => void) | null = null;
  send = vi.fn();
  close = vi.fn();
  constructor() {
    sockets.push(this);
  }
}

describe("WsApiClient locked-session reconnect pause", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.resetModules();
    sockets.length = 0;
    currentTokenValue = "tok-locked";
    vi.stubGlobal("WebSocket", FakeWebSocket);
    vi.doMock("../../api/client-base", () => ({
      wsHost: () => "localhost:8080",
    }));
    vi.doMock("virtual:extensions", () => ({
      getRequestHeaders: () => ({
        Authorization: `Bearer ${currentTokenValue}`,
      }),
    }));
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("pauses 3-second reconnects on encryption_unlock_required and 4403, then resumes on unlock", async () => {
    const mod = await import("./WsApiClient");
    expect(sockets.length).toBe(1);
    const first = sockets[0];
    first.onopen?.();
    first.onmessage?.({
      data: JSON.stringify({ type: "encryption_unlock_required" }),
    });
    first.onclose?.({ code: 4403 });

    expect(mod.isUnlockRequired()).toBe(true);

    // Advance well past the 3000ms reconnect backoff: no storm!
    vi.advanceTimersByTime(15_000);
    expect(sockets.length).toBe(1);

    // Unlocking updates token and calls resumeAfterEncryptionUnlock()
    currentTokenValue = "tok-unlocked";
    mod.resumeAfterEncryptionUnlock();
    expect(mod.isUnlockRequired()).toBe(false);
    expect(sockets.length).toBe(2);
  });

  it("pauses reconnects on close code 4403 even without prior JSON frame", async () => {
    const mod = await import("./WsApiClient");
    const first = sockets[0];
    first.onclose?.({ code: 4403 });
    expect(mod.isUnlockRequired()).toBe(true);
    vi.advanceTimersByTime(10_000);
    expect(sockets.length).toBe(1);
  });

  it("still reconnects after 3s on normal non-4403 disconnect", async () => {
    const mod = await import("./WsApiClient");
    const first = sockets[0];
    first.onclose?.({ code: 1006 });
    expect(mod.isUnlockRequired()).toBe(false);
    vi.advanceTimersByTime(3000);
    expect(sockets.length).toBe(2);
  });
});
