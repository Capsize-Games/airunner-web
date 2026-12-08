import { isLoopbackHostname } from "./fetchGuard";
import { normalizeNostrPubkey } from "./nostrBech32";

export const NOSTR_STATE_STORAGE_KEY = "uwuchat_nostr_state_v1";
export const DEFAULT_NOSTR_RELAYS = ["wss://relay.damus.io", "wss://nos.lol"];
export type NostrIdentityMode = "nip07" | "readonly";
export interface UnsignedNostrEvent {
  created_at: number; kind: number; tags: string[][]; content: string; pubkey?: string;
}
export interface SignedNostrEvent extends UnsignedNostrEvent {
  id: string; pubkey: string; sig: string;
}
export interface WindowNostr {
  getPublicKey(): Promise<string>;
  signEvent(ev: UnsignedNostrEvent): Promise<SignedNostrEvent>;
}
export interface NostrProfile { pubkey: string; npub: string; mode: NostrIdentityMode; }
export interface StoredNostrState extends NostrProfile { relays: string[]; socialOrigin: string; }
interface WindowWithNostr extends Window { nostr?: WindowNostr; }

function getWindowNostr(): WindowNostr | undefined {
  if (typeof window === "undefined") return undefined;
  return (window as WindowWithNostr).nostr;
}

export function hasNip07Signer(): boolean {
  const signer = getWindowNostr();
  return Boolean(
    signer &&
      typeof signer.getPublicKey === "function" &&
      typeof signer.signEvent === "function",
  );
}

export function getNip07Signer(): WindowNostr {
  const signer = getWindowNostr();
  if (!signer || typeof signer.getPublicKey !== "function" || typeof signer.signEvent !== "function") {
    throw new Error("No NIP-07 browser signer extension detected.");
  }
  return signer;
}

export async function connectNip07(): Promise<NostrProfile> {
  const signer = getNip07Signer();
  const rawPubkey = await signer.getPublicKey();
  const { hex, npub } = normalizeNostrPubkey(rawPubkey);
  return { pubkey: hex, npub, mode: "nip07" };
}

export function attachReadonlyNpub(input: string): NostrProfile {
  const { hex, npub } = normalizeNostrPubkey(input);
  return { pubkey: hex, npub, mode: "readonly" };
}

function isSafeRelayUrl(item: string): boolean {
  try {
    const parsed = new URL(item);
    const scheme = parsed.protocol.toLowerCase();
    return scheme === "wss:" || (scheme === "ws:" && isLoopbackHostname(parsed.hostname));
  } catch {
    return false;
  }
}

function sanitizeRelays(relays: unknown): string[] {
  if (!Array.isArray(relays)) return [...DEFAULT_NOSTR_RELAYS];
  const clean = relays
    .filter((item): item is string => typeof item === "string")
    .map((item) => item.trim())
    .filter(isSafeRelayUrl);
  return clean.length > 0 ? [...new Set(clean)] : [...DEFAULT_NOSTR_RELAYS];
}

function sanitizeState(raw: unknown): StoredNostrState | null {
  if (!raw || typeof raw !== "object") return null;
  const obj = raw as Record<string, unknown>;
  if ("nsec" in obj) return null;
  if (obj.mode !== "nip07" && obj.mode !== "readonly") return null;
  const keyInput = typeof obj.pubkey === "string" ? obj.pubkey : typeof obj.npub === "string" ? obj.npub : "";
  if (!keyInput) return null;
  const { hex, npub } = normalizeNostrPubkey(keyInput);
  return {
    pubkey: hex,
    npub,
    mode: obj.mode,
    relays: sanitizeRelays(obj.relays),
    socialOrigin: typeof obj.socialOrigin === "string" ? obj.socialOrigin.trim() : "",
  };
}

export function loadNostrState(): StoredNostrState | null {
  if (typeof localStorage === "undefined") return null;
  try {
    const raw = localStorage.getItem(NOSTR_STATE_STORAGE_KEY);
    if (!raw) return null;
    return sanitizeState(JSON.parse(raw));
  } catch {
    return null;
  }
}

export function saveNostrState(state: StoredNostrState): StoredNostrState {
  const clean = sanitizeState(state);
  if (!clean) throw new Error("Invalid Nostr identity state.");
  if (typeof localStorage !== "undefined") localStorage.setItem(NOSTR_STATE_STORAGE_KEY, JSON.stringify(clean));
  return clean;
}

export function clearNostrState(): void {
  if (typeof localStorage !== "undefined") localStorage.removeItem(NOSTR_STATE_STORAGE_KEY);
}

async function sha256Hex(text: string): Promise<string> {
  const bytes = new TextEncoder().encode(text);
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(digest))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

function toBase64Utf8(value: string): string {
  const bytes = new TextEncoder().encode(value);
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary);
}

function assertSignedEvent(ev: unknown, expectedKind: number): SignedNostrEvent {
  if (!ev || typeof ev !== "object") {
    throw new Error("Signer returned an invalid Nostr event.");
  }
  const obj = ev as Record<string, unknown>;
  if (
    typeof obj.id !== "string" ||
    typeof obj.pubkey !== "string" ||
    typeof obj.sig !== "string" ||
    typeof obj.created_at !== "number" ||
    obj.kind !== expectedKind ||
    !Array.isArray(obj.tags) ||
    typeof obj.content !== "string"
  ) {
    throw new Error("Signer returned an incomplete Nostr event.");
  }
  normalizeNostrPubkey(obj.pubkey);
  return ev as SignedNostrEvent;
}

export async function buildNip98Header(opts: {
  url: string;
  method: string;
  body?: string;
  signer: WindowNostr;
}): Promise<string> {
  const tags: string[][] = [
    ["u", opts.url],
    ["method", opts.method.toUpperCase()],
  ];
  if (typeof opts.body === "string" && opts.body.length > 0) {
    tags.push(["payload", await sha256Hex(opts.body)]);
  }
  const signed = await opts.signer.signEvent({
    kind: 27235,
    created_at: Math.floor(Date.now() / 1000),
    tags,
    content: "",
  });
  const validated = assertSignedEvent(signed, 27235);
  return `Nostr ${toBase64Utf8(JSON.stringify(validated))}`;
}

export async function buildSignedTextNote(
  content: string,
  tags: string[][],
  signer: WindowNostr,
): Promise<SignedNostrEvent> {
  if (!content.trim()) {
    throw new Error("Note content cannot be empty.");
  }
  const signed = await signer.signEvent({
    kind: 1,
    created_at: Math.floor(Date.now() / 1000),
    tags: Array.isArray(tags) ? tags : [],
    content,
  });
  return assertSignedEvent(signed, 1);
}
