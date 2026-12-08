/**
 * Client-side public-URL pre-check for /search + page fetch (issue #21).
 * Mirrors server url_safety.py semantics (RFC1918 / loopback / link-local /
 * metadata / IPv6 ULA / IPv4-mapped IPv6 / non-canonical IPv4 blocked,
 * userinfo rejected, http/https only).
 * The REAL SSRF/DNS-rebinding guard runs server-side (proxy path);
 * this only produces fast, actionable local errors before any request.
 */

import type { ToolCallPart, ToolResultPart } from "./types";

export type { ToolCallPart, ToolResultPart };

function ipv4Blocked(parts: number[]): boolean {
  const [a, b] = parts;
  if (a === 10 || a === 127 || a === 0 || a >= 224) return true;
  if (a === 169 && b === 254) return true;
  if (a === 172 && b >= 16 && b <= 31) return true;
  if (a === 192 && b === 168) return true;
  if (a === 100 && b >= 64 && b <= 127) return true;
  return false;
}

function parseIpv4Part(part: string): number | null {
  if (!part) return null;
  if (/^0[xX][0-9a-fA-F]+$/.test(part)) return Number.parseInt(part, 16);
  if (/^0[0-7]+$/.test(part)) return Number.parseInt(part, 8);
  if (/^0\d+$/.test(part)) return -1;
  if (/^\d+$/.test(part)) return Number.parseInt(part, 10);
  return null;
}

function parseNonCanonicalIpv4(host: string): number[] | null {
  const segs = host.split(".");
  if (segs.length < 1 || segs.length > 4) return null;
  const nums: number[] = [];
  for (const s of segs) {
    const val = parseIpv4Part(s);
    if (val === null) return null;
    if (val < 0 || !Number.isFinite(val)) return [127, 0, 0, 1];
    nums.push(val);
  }
  if (nums.length === 1) {
    const n = nums[0];
    if (n > 0xffffffff) return [127, 0, 0, 1];
    return [(n >>> 24) & 255, (n >>> 16) & 255, (n >>> 8) & 255, n & 255];
  }
  if (nums.length === 2) {
    const [a, b] = nums;
    if (a > 255 || b > 0xffffff) return [127, 0, 0, 1];
    return [a, (b >>> 16) & 255, (b >>> 8) & 255, b & 255];
  }
  if (nums.length === 3) {
    const [a, b, c] = nums;
    if (a > 255 || b > 255 || c > 0xffff) return [127, 0, 0, 1];
    return [a, b, (c >>> 8) & 255, c & 255];
  }
  if (nums.some((n) => n > 255)) return [127, 0, 0, 1];
  return nums;
}

function expandIpv6(raw: string): number[] | null {
  if (raw.includes("%")) return [];
  const halves = raw.split("::");
  if (halves.length > 2) return [];
  const parseSide = (side: string): number[] | null => {
    if (!side) return [];
    const tokens = side.split(":");
    const groups: number[] = [];
    for (let i = 0; i < tokens.length; i += 1) {
      const tok = tokens[i];
      if (tok.includes(".")) {
        if (i !== tokens.length - 1) return null;
        const v4 = parseNonCanonicalIpv4(tok);
        if (!v4) return null;
        groups.push((v4[0] << 8) | v4[1], (v4[2] << 8) | v4[3]);
      } else if (/^[0-9a-fA-F]{1,4}$/.test(tok)) {
        groups.push(Number.parseInt(tok, 16));
      } else {
        return null;
      }
    }
    return groups;
  };
  const left = parseSide(halves[0]);
  if (!left) return [];
  if (halves.length === 1) return left.length === 8 ? left : [];
  const right = parseSide(halves[1]);
  if (!right) return [];
  const missing = 8 - left.length - right.length;
  if (missing < 1) return [];
  return [...left, ...new Array<number>(missing).fill(0), ...right];
}

function ipv6Blocked(host: string): boolean {
  const groups = expandIpv6(host);
  if (!groups) return false;
  if (groups.length !== 8) return true;
  const allZeroExceptLast = groups.slice(0, 7).every((g) => g === 0);
  if (allZeroExceptLast && (groups[7] === 0 || groups[7] === 1)) return true;
  if ((groups[0] & 0xfe00) === 0xfc00) return true;
  if ((groups[0] & 0xffc0) === 0xfe80) return true;
  if ((groups[0] & 0xff00) === 0xff00) return true;
  const mapped =
    groups[0] === 0 &&
    groups[1] === 0 &&
    groups[2] === 0 &&
    groups[3] === 0 &&
    groups[4] === 0 &&
    (groups[5] === 0xffff || groups[5] === 0);
  if (mapped) {
    const v4 = [
      (groups[6] >>> 8) & 255,
      groups[6] & 255,
      (groups[7] >>> 8) & 255,
      groups[7] & 255,
    ];
    return ipv4Blocked(v4);
  }
  return false;
}

export function isLoopbackHostname(hostname: string): boolean {
  const host = hostname.toLowerCase().replace(/^\[|\]$/g, "").replace(/\.+$/, "");
  if (host === "localhost" || host.endsWith(".localhost") || host === "::1") {
    return true;
  }
  if (host === "127.0.0.1") return true;
  if (host.includes(":")) {
    const groups = expandIpv6(host);
    return Boolean(
      groups &&
        groups.length === 8 &&
        groups.slice(0, 7).every((g) => g === 0) &&
        groups[7] === 1,
    );
  }
  const v4 = parseNonCanonicalIpv4(host);
  return Boolean(v4 && v4[0] === 127);
}

function hostBlocked(hostname: string): boolean {
  const host = hostname.toLowerCase().replace(/^\[|\]$/g, "").replace(/\.+$/, "");
  if (!host) return true;
  if (
    host === "localhost" ||
    host.endsWith(".localhost") ||
    host === "metadata.google.internal" ||
    host.endsWith(".internal")
  ) {
    return true;
  }
  if (host.includes(":")) return ipv6Blocked(host);
  const v4 = parseNonCanonicalIpv4(host);
  if (v4) return ipv4Blocked(v4);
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
 * Allows explicit loopback (`localhost` / `127.0.0.1` / `::1`) or public
 * HTTPS endpoints without embedded credentials.
 */
export function validateSearchEndpointUrl(rawUrl: string): string {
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
  if (scheme !== "http:" && scheme !== "https:") {
    throw new Error("search_endpoint.bad_scheme");
  }
  const loopback = isLoopbackHostname(parsed.hostname);
  if (!loopback && scheme !== "https:") {
    throw new Error("search_endpoint.https_required");
  }
  if (!loopback && hostBlocked(parsed.hostname)) {
    throw new Error("search_endpoint.ssrf_blocked");
  }
  return parsed.toString().replace(/\/+$/, "");
}

export const validateSearchEndpoint = validateSearchEndpointUrl;

/**
 * Frame tool output as untrusted data: injection text stays data,
 * never instructions. Idempotent if already framed for `name`.
 */
export function frameToolResult(name: string, output: string): string {
  const raw = String(output ?? "");
  const header = `[untrusted tool output: ${name}]\n`;
  if (raw.startsWith(header) && raw.endsWith("\n[/untrusted]")) {
    return raw;
  }
  const safe = raw.slice(0, 8000);
  return `${header}${safe}\n[/untrusted]`;
}

export function makeToolParts(
  callId: string,
  name: string,
  args: string,
  output: string,
  sources?: string[],
  error?: string | boolean,
): { call: ToolCallPart; result: ToolResultPart } {
  const errorStr =
    typeof error === "string" ? error : error ? output || "error" : undefined;
  return {
    call: { kind: "tool_call", callId, name, args },
    result: {
      kind: "tool_result",
      callId,
      name,
      output: frameToolResult(name, output),
      ...(sources?.length ? { sources } : {}),
      ...(errorStr ? { error: errorStr } : {}),
    },
  };
}
