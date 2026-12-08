import { isLoopbackHostname } from "./fetchGuard";
import {
  buildNip98Header,
  type SignedNostrEvent,
  type WindowNostr,
} from "./nostrIdentity";

export interface CapsizeSocialNostrLink {
  nostr_pubkey: string;
  created_at: string;
}

export interface CapsizeSocialRelayPublishResponse {
  event_id: string;
  results: Array<{ relay: string; accepted: boolean; error?: string }>;
}

export interface CapsizeSocialRelayFeedResponse {
  events: SignedNostrEvent[];
  errors: Array<{ relay: string; error: string }>;
}

export function validateSocialOrigin(origin: string): string {
  const trimmed = (origin || "").trim();
  if (!trimmed) throw new Error("Capsize Social URL is required.");
  let parsed: URL;
  try {
    parsed = new URL(trimmed);
  } catch {
    throw new Error("Capsize Social URL is invalid.");
  }
  if (parsed.username || parsed.password) {
    throw new Error("Capsize Social URL must not embed credentials.");
  }
  const scheme = parsed.protocol.toLowerCase();
  const loopback = isLoopbackHostname(parsed.hostname);
  if (scheme !== "https:" && !(scheme === "http:" && loopback)) {
    throw new Error("Capsize Social URL must use https:// (or http:// on loopback).");
  }
  return parsed.origin;
}

async function readErrorMessage(res: Response, fallback: string): Promise<string> {
  const body = (await res.json().catch(() => ({}))) as { detail?: string; error?: string };
  return body.detail || body.error || `${fallback} (${res.status})`;
}

function bearerHeader(accessToken: string): Record<string, string> {
  const clean = accessToken.trim();
  if (!clean) throw new Error("Capsize access token is required.");
  return { Authorization: `Bearer ${clean}` };
}

function apiKeyHeader(apiKey?: string): Record<string, string> {
  const clean = (apiKey || "").trim();
  return clean ? { "X-API-Key": clean } : {};
}

export async function linkNostrToCapsizeSocial(opts: {
  socialOrigin: string;
  accessToken: string;
  signer: WindowNostr;
}): Promise<CapsizeSocialNostrLink> {
  const origin = validateSocialOrigin(opts.socialOrigin);
  const url = `${origin}/api/social/nostr-link`;
  const body = "{}";
  const nip98 = await buildNip98Header({
    url,
    method: "POST",
    body,
    signer: opts.signer,
  });
  const res = await fetch(url, {
    method: "POST",
    headers: {
      ...bearerHeader(opts.accessToken),
      "X-Nostr-Proof": nip98,
      "Content-Type": "application/json",
    },
    body,
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await readErrorMessage(res, "Nostr link failed"));
  return (await res.json()) as CapsizeSocialNostrLink;
}

export async function getCapsizeSocialNostrLink(opts: {
  socialOrigin: string;
  accessToken: string;
}): Promise<CapsizeSocialNostrLink | null> {
  const origin = validateSocialOrigin(opts.socialOrigin);
  const res = await fetch(`${origin}/api/social/nostr-link`, {
    headers: bearerHeader(opts.accessToken),
    cache: "no-store",
  });
  if (res.status === 404) return null;
  if (!res.ok) throw new Error(await readErrorMessage(res, "Nostr link status failed"));
  return (await res.json()) as CapsizeSocialNostrLink;
}

export async function unlinkNostrFromCapsizeSocial(opts: {
  socialOrigin: string;
  accessToken: string;
}): Promise<void> {
  const origin = validateSocialOrigin(opts.socialOrigin);
  const res = await fetch(`${origin}/api/social/nostr-link`, {
    method: "DELETE",
    headers: bearerHeader(opts.accessToken),
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await readErrorMessage(res, "Nostr unlink failed"));
}

export async function publishViaCapsizeSocial(opts: {
  socialOrigin: string;
  apiKey?: string;
  event: SignedNostrEvent;
}): Promise<CapsizeSocialRelayPublishResponse> {
  const origin = validateSocialOrigin(opts.socialOrigin);
  const res = await fetch(`${origin}/api/nostr-relay/publish`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...apiKeyHeader(opts.apiKey) },
    body: JSON.stringify(opts.event),
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await readErrorMessage(res, "Relay publish failed"));
  return (await res.json()) as CapsizeSocialRelayPublishResponse;
}

export async function fetchFeedViaCapsizeSocial(opts: {
  socialOrigin: string;
  apiKey?: string;
  authors?: string[];
  limit?: number;
}): Promise<CapsizeSocialRelayFeedResponse> {
  const origin = validateSocialOrigin(opts.socialOrigin);
  const params = new URLSearchParams();
  for (const author of opts.authors ?? []) {
    if (author.trim()) params.append("authors", author.trim());
  }
  if (typeof opts.limit === "number") {
    params.set("limit", String(Math.max(1, Math.min(500, Math.floor(opts.limit)))));
  }
  const query = params.toString();
  const url = `${origin}/api/nostr-relay/feed${query ? `?${query}` : ""}`;
  const res = await fetch(url, { headers: apiKeyHeader(opts.apiKey), cache: "no-store" });
  if (!res.ok) throw new Error(await readErrorMessage(res, "Relay feed failed"));
  return (await res.json()) as CapsizeSocialRelayFeedResponse;
}
