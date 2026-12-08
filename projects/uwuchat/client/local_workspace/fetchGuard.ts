/**
 * Client-side public-URL pre-check for /search + page fetch (issue #21).
 * Mirrors server url_safety.py semantics (RFC1918 / loopback / link-local /
 * metadata ranges blocked, userinfo rejected, http/https only).
 * The REAL SSRF/DNS-rebinding guard runs server-side (proxy path);
 * this only produces fast, actionable local errors before any request.
 */

const IPV4_RE = /^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/;

function ipv4Blocked(parts: number[]): boolean {
  const [a, b] = parts;
  if (a === 10) return true;
  if (a === 127) return true;
  if (a === 169 && b === 254) return true;
  if (a === 172 && b >= 16 && b <= 31) return true;
  if (a === 192 && b === 168) return true;
  if (a === 0 || a >= 224) return true;
  return false;
}

function hostBlocked(hostname: string): boolean {
  const host = hostname.toLowerCase().replace(/^\[|\]$/g, "");
  if (host === "localhost" || host === "::1") return true;
  if (host.endsWith(".localhost")) return true;
  const m = IPV4_RE.exec(host);
  if (m) {
    const parts = [1, 2, 3, 4].map((i) => Number(m[i]));
    if (parts.some((n) => n > 255)) return true;
    return ipv4Blocked(parts);
  }
  return false;
}

export function validatePublicFetchUrl(rawUrl: string): string {
  const raw = (rawUrl || "").trim();
  if (!raw) throw new Error("search_fetch.missing_url");
  let parsed: URL;
  try {
    parsed = new URL(raw);
  } catch {
    throw new Error("search_fetch.invalid_url");
  }
  const scheme = parsed.protocol.toLowerCase();
  if (scheme !== "http:" && scheme !== "https:") {
    throw new Error("search_fetch.unsupported_scheme");
  }
  if (parsed.username || parsed.password) {
    throw new Error("search_fetch.userinfo_not_allowed");
  }
  if (!parsed.hostname) throw new Error("search_fetch.missing_host");
  if (hostBlocked(parsed.hostname)) {
    throw new Error("search_fetch.ssrf_blocked");
  }
  return parsed.toString();
}

/**
 * User-configured CORS-enabled search endpoint validation.
 * HTTPS-only for non-loopback hosts; no embedded credentials.
 */
export function validateSearchEndpoint(rawUrl: string): string {
  const raw = (rawUrl || "").trim();
  if (!raw) throw new Error("search_endpoint.missing");
  let parsed: URL;
  try {
    parsed = new URL(raw);
  } catch {
    throw new Error("search_endpoint.invalid");
  }
  if (parsed.username || parsed.password) {
    throw new Error("search_endpoint.no_credentials");
  }
  const scheme = parsed.protocol.toLowerCase();
  const loopback =
    parsed.hostname === "localhost" || parsed.hostname === "127.0.0.1";
  if (!loopback && scheme !== "https:") {
    throw new Error("search_endpoint.https_required");
  }
  if (scheme !== "http:" && scheme !== "https:") {
    throw new Error("search_endpoint.bad_scheme");
  }
  return parsed.toString().replace(/\/+$/, "");
}

/**
 * Frame tool output as untrusted data: injection text stays data,
 * never instructions. Callers render the returned block verbatim.
 */
export function frameToolResult(name: string, output: string): string {
  const safe = String(output ?? "").slice(0, 8000);
  return `[untrusted tool output: ${name}]\n${safe}\n[/untrusted]`;
}

/** Inspectable tool_call / tool_result parts (v2-compatible shape). */
export interface ToolCallPart {
  kind: "tool_call";
  callId: string;
  name: string;
  args: string;
}

export interface ToolResultPart {
  kind: "tool_result";
  callId: string;
  name: string;
  output: string;
  sources?: string[];
  error?: boolean;
}

export function makeToolParts(
  callId: string,
  name: string,
  args: string,
  output: string,
  sources?: string[],
  error?: boolean,
): { call: ToolCallPart; result: ToolResultPart } {
  return {
    call: { kind: "tool_call", callId, name, args },
    result: {
      kind: "tool_result",
      callId,
      name,
      output: frameToolResult(name, output),
      sources,
      error,
    },
  };
}
