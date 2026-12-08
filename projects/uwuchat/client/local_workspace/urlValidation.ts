import { DEFAULT_ENDPOINTS } from "./defaults";
import { isLoopbackHostname } from "./fetchGuard";
import type { LocalProviderKind } from "./types";

function isPrivateOrLoopbackHost(hostname: string): boolean {
  const host = hostname.toLowerCase().replace(/^\[|\]$/g, "");
  if (host === "localhost" || host === "127.0.0.1" || host === "::1") {
    return true;
  }
  if (/^127\.\d{1,3}\.\d{1,3}\.\d{1,3}$/.test(host)) return true;
  if (/^10\.\d{1,3}\.\d{1,3}\.\d{1,3}$/.test(host)) return true;
  if (/^192\.168\.\d{1,3}\.\d{1,3}$/.test(host)) return true;
  const rfc172 = /^172\.(\d{1,3})\.\d{1,3}\.\d{1,3}$/.exec(host);
  if (rfc172) {
    const second = Number(rfc172[1]);
    return second >= 16 && second <= 31;
  }
  return false;
}

function parseDirectUrl(kind: LocalProviderKind, rawUrl: string): URL {
  const candidate = (rawUrl || DEFAULT_ENDPOINTS[kind]).trim();
  let parsed: URL;
  try {
    parsed = new URL(candidate);
  } catch {
    throw new Error("Local engine URL is invalid.");
  }
  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    throw new Error("Local engine URL must use http:// or https://.");
  }
  if (parsed.username || parsed.password) {
    throw new Error("Local engine URL must not embed credentials.");
  }
  if (!isPrivateOrLoopbackHost(parsed.hostname)) {
    throw new Error(
      "Local engine URL must target loopback (127.0.0.1 / localhost) or private LAN.",
    );
  }
  return parsed;
}

/**
 * Validated origin (no trailing path) for native `/api/v1/*` endpoints.
 * OpenRouter has no native endpoints, so its default origin is returned.
 */
export function validateDirectOrigin(
  kind: LocalProviderKind,
  rawUrl: string,
): string {
  if (kind === "openrouter") {
    throw new Error("OpenRouter uses the hosted API origin.");
  }
  return parseDirectUrl(kind, rawUrl).origin;
}

export function validateDirectBaseUrl(
  kind: LocalProviderKind,
  rawUrl: string,
): string {
  if (kind === "openrouter") return DEFAULT_ENDPOINTS.openrouter;
  const parsed = parseDirectUrl(kind, rawUrl);
  const clean = `${parsed.origin}${parsed.pathname}`.replace(/\/+$/, "");
  return clean.endsWith("/v1") ? clean : `${clean}/v1`;
}

/**
 * Validate an optional custom OpenAI-compatible voice endpoint.
 * Allows loopback (http/https) or public HTTPS without embedded credentials.
 */
export function validateCustomVoiceEndpoint(rawUrl: string): string {
  const raw = (rawUrl || "").trim();
  if (!raw) throw new Error("Voice endpoint URL is missing.");
  let parsed: URL;
  try {
    parsed = new URL(raw);
  } catch {
    throw new Error("Voice endpoint URL is invalid.");
  }
  if (parsed.username || parsed.password) {
    throw new Error("Voice endpoint URL must not embed credentials.");
  }
  const scheme = parsed.protocol.toLowerCase();
  if (scheme !== "http:" && scheme !== "https:") {
    throw new Error("Voice endpoint URL must use http:// or https://.");
  }
  if (!isLoopbackHostname(parsed.hostname) && scheme !== "https:") {
    throw new Error("Voice endpoint URL must use https:// off loopback.");
  }
  const clean = `${parsed.origin}${parsed.pathname}`.replace(/\/+$/, "");
  if (parsed.pathname === "/" || parsed.pathname === "") {
    return `${clean}/v1`;
  }
  return clean;
}
