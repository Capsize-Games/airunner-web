import { DEFAULT_ENDPOINTS } from "./defaults";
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

export function validateDirectOrigin(
  kind: LocalProviderKind,
  rawUrl: string,
): string {
  if (kind === "openrouter") {
    throw new Error("OpenRouter uses the hosted API origin.");
  }
  const fallback =
    kind === "ollama"
      ? "http://127.0.0.1:11434"
      : "http://127.0.0.1:8080";
  const candidate = (rawUrl || fallback).trim();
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
  return parsed.origin;
}

export function validateDirectBaseUrl(
  kind: LocalProviderKind,
  rawUrl: string,
): string {
  if (kind === "openrouter") return DEFAULT_ENDPOINTS.openrouter;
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
  const clean = `${parsed.origin}${parsed.pathname}`.replace(/\/+$/, "");
  return clean.endsWith("/v1") ? clean : `${clean}/v1`;
}
