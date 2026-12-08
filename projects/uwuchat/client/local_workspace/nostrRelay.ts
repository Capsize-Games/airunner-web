import { isLoopbackHostname } from "./fetchGuard";
import { normalizeNostrPubkey } from "./nostrBech32";
import type { SignedNostrEvent } from "./nostrIdentity";

export interface RelayPublishResult {
  relay: string;
  ok: boolean;
  message: string;
}

const HEX64_RE = /^[0-9a-f]{64}$/;
const HEX128_RE = /^[0-9a-f]{128}$/;

export function validateRelayUrl(raw: string): string {
  const trimmed = (raw || "").trim();
  if (!trimmed) throw new Error("Nostr relay URL is missing.");
  let parsed: URL;
  try {
    parsed = new URL(trimmed);
  } catch {
    throw new Error("Nostr relay URL is invalid.");
  }
  if (parsed.username || parsed.password) {
    throw new Error("Nostr relay URL must not embed credentials.");
  }
  const scheme = parsed.protocol.toLowerCase();
  const loopback = isLoopbackHostname(parsed.hostname);
  if (scheme !== "wss:" && !(scheme === "ws:" && loopback)) {
    throw new Error("Nostr relay must use wss:// (or ws://127.0.0.1 / localhost).");
  }
  if (!parsed.hostname) throw new Error("Nostr relay URL is missing a host.");
  const href = parsed.toString();
  return parsed.pathname === "/" && href.endsWith("/") ? href.slice(0, -1) : href;
}

function safeClose(ws: WebSocket): void {
  try {
    ws.close();
  } catch {
    // Ignore close errors from already-closed or stubbed sockets.
  }
}

function parseRelayFrame(data: unknown): unknown[] | null {
  if (typeof data !== "string") return null;
  try {
    const parsed = JSON.parse(data) as unknown;
    return Array.isArray(parsed) ? parsed : null;
  } catch {
    return null;
  }
}

function isValidAuthorNote(ev: unknown, expectedHex: string): ev is SignedNostrEvent {
  if (!ev || typeof ev !== "object") return false;
  const obj = ev as Record<string, unknown>;
  if (
    typeof obj.id !== "string" ||
    !HEX64_RE.test(obj.id.toLowerCase()) ||
    typeof obj.pubkey !== "string" ||
    obj.pubkey.toLowerCase() !== expectedHex ||
    obj.kind !== 1 ||
    typeof obj.created_at !== "number" ||
    !Number.isFinite(obj.created_at) ||
    typeof obj.content !== "string" ||
    typeof obj.sig !== "string" ||
    !HEX128_RE.test(obj.sig.toLowerCase()) ||
    !Array.isArray(obj.tags)
  ) {
    return false;
  }
  return obj.tags.every(
    (tag) => Array.isArray(tag) && tag.every((item) => typeof item === "string"),
  );
}

export function publishEventToRelay(
  relayUrl: string,
  event: SignedNostrEvent,
  timeoutMs = 6000,
): Promise<RelayPublishResult> {
  const url = validateRelayUrl(relayUrl);
  return new Promise((resolve) => {
    let settled = false;
    const ws = new WebSocket(url);
    const done = (ok: boolean, message: string) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      safeClose(ws);
      resolve({ relay: url, ok, message });
    };
    const timer = setTimeout(() => done(false, "Relay timed out."), timeoutMs);
    ws.addEventListener("open", () => {
      ws.send(JSON.stringify(["EVENT", event]));
    });
    ws.addEventListener("message", (evt) => {
      const frame = parseRelayFrame((evt as MessageEvent).data);
      if (frame && frame[0] === "OK" && frame[1] === event.id) {
        done(Boolean(frame[2]), typeof frame[3] === "string" ? frame[3] : "");
      }
    });
    ws.addEventListener("error", () => done(false, "Relay connection failed."));
    ws.addEventListener("close", () => done(false, "Relay closed connection."));
  });
}

export async function publishEventToRelays(
  relays: string[],
  event: SignedNostrEvent,
  timeoutMs = 6000,
): Promise<RelayPublishResult[]> {
  const unique = [...new Set(relays.map(validateRelayUrl))];
  if (unique.length === 0) {
    throw new Error("At least one Nostr relay URL is required.");
  }
  return Promise.all(unique.map((url) => publishEventToRelay(url, event, timeoutMs)));
}

function fetchNotesFromRelay(
  url: string,
  authorHex: string,
  limit: number,
  timeoutMs: number,
): Promise<SignedNostrEvent[]> {
  return new Promise((resolve) => {
    let settled = false;
    const subId = `uwu-${Math.random().toString(36).slice(2, 10)}`;
    const notes: SignedNostrEvent[] = [];
    const ws = new WebSocket(url);
    const finish = () => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      safeClose(ws);
      resolve(notes);
    };
    const timer = setTimeout(finish, timeoutMs);
    ws.addEventListener("open", () => {
      ws.send(JSON.stringify(["REQ", subId, { kinds: [1], authors: [authorHex], limit }]));
    });
    ws.addEventListener("message", (evt) => {
      const frame = parseRelayFrame((evt as MessageEvent).data);
      if (!frame) return;
      if (frame[0] === "EVENT" && frame[1] === subId && isValidAuthorNote(frame[2], authorHex)) {
        notes.push(frame[2]);
      } else if ((frame[0] === "EOSE" || frame[0] === "CLOSED") && frame[1] === subId) {
        finish();
      }
    });
    ws.addEventListener("error", finish);
    ws.addEventListener("close", finish);
  });
}

export async function fetchAuthorNotes(
  relays: string[],
  pubkeyHex: string,
  limit = 20,
  timeoutMs = 6000,
): Promise<SignedNostrEvent[]> {
  const { hex } = normalizeNostrPubkey(pubkeyHex);
  const unique = [...new Set(relays.map(validateRelayUrl))];
  if (unique.length === 0) {
    throw new Error("At least one Nostr relay URL is required.");
  }
  const safeLimit = Math.max(1, Math.min(200, Math.floor(limit)));
  const perRelay = await Promise.all(
    unique.map((url) => fetchNotesFromRelay(url, hex, safeLimit, timeoutMs)),
  );
  const dedup = new Map<string, SignedNostrEvent>();
  for (const list of perRelay) {
    for (const note of list) dedup.set(note.id, note);
  }
  return Array.from(dedup.values())
    .sort((a, b) => b.created_at - a.created_at)
    .slice(0, safeLimit);
}
