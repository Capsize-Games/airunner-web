/**
 * Browser-safe ToolBroker (issue #21).
 * Offline-safe local utilities run with zero network. Networked /search
 * goes ONLY to an explicitly user-configured CORS-enabled endpoint or a
 * connected local proxy (server-side SSRF guards apply there).
 * Discovery is read-only and never exposes secrets.
 */

import {
  canUseImageTool,
  canUseMemoryTool,
  canUseNetworkedTool,
  type CharacterLike,
  type SlashCommandName,
} from "./tools";
import { frameToolResult, validatePublicFetchUrl } from "./fetchGuard";
import { uuidv4 } from "./uuid";

export interface McpServiceView {
  id: string;
  label: string;
  status: "connected" | "loading" | "unavailable" | "empty";
  toolCount: number;
  tools: string[];
}

export interface BrokerContext {
  character: CharacterLike | null;
  searchEndpoint?: string;
  proxyBaseUrl?: string;
  signedIn?: boolean;
  mcpServices?: McpServiceView[];
  skills?: Array<{ id: string; description: string }>;
  remember?: (fact: string) => void;
  forget?: (fact: string) => void;
  listMemories?: () => string[];
  requestImage?: (prompt: string) => Promise<string>;
  fetchFn?: typeof fetch;
}

export interface BrokerResult {
  refused: boolean;
  text: string;
  sources?: string[];
  callId: string;
  command: SlashCommandName | "help-alias";
}

function calcExpression(expr: string): string {
  const clean = expr.trim().slice(0, 120);
  if (!/^[0-9+\-*/(). %^]*$/.test(clean) || !clean) {
    throw new Error("calc.invalid");
  }
  const jsExpr = clean.replace(/\^/g, "**");
  let value: unknown;
  try {
    value = Function(`"use strict"; return (${jsExpr});`)() as unknown;
  } catch {
    throw new Error("calc.invalid");
  }
  if (typeof value !== "number" || !Number.isFinite(value)) {
    throw new Error("calc.invalid");
  }
  return String(value);
}

function describeCatalog(ctx: BrokerContext, kind: string): string {
  if (kind === "mcp") {
    const services = ctx.mcpServices ?? [];
    if (!services.length) return "mcp.empty";
    return services
      .map((s) => `${s.label}: ${s.status} (${s.toolCount} tools)`)
      .join("\n");
  }
  if (kind === "tools") {
    const tools = (ctx.mcpServices ?? []).flatMap((s) => s.tools);
    if (!tools.length) return "tools.empty";
    return tools.join(", ");
  }
  const skills = ctx.skills ?? [];
  if (!skills.length) return "skills.empty";
  return skills.map((s) => `${s.id}: ${s.description}`).join("\n");
}

async function runSearch(
  query: string,
  ctx: BrokerContext,
): Promise<{ text: string; sources: string[] }> {
  if (!canUseNetworkedTool(ctx.character)) {
    throw new Error("search.refused_no_permission");
  }
  const endpoint = (ctx.searchEndpoint || "").trim();
  const proxy = (ctx.proxyBaseUrl || "").trim();
  if (!endpoint && !proxy) {
    throw new Error("search.no_endpoint_configured");
  }
  const fetchImpl = ctx.fetchFn ?? fetch;
  const target = endpoint || `${proxy.replace(/\/+$/, "")}/search`;
  const url = `${target}?q=${encodeURIComponent(query)}`;
  validatePublicFetchUrl(endpoint || "https://example.com/");
  let res: Response;
  try {
    res = await fetchImpl(url, { method: "GET" });
  } catch {
    throw new Error("search.cors_or_network_blocked");
  }
  if (!res.ok) throw new Error(`search.http_${res.status}`);
  const data = (await res.json()) as {
    results?: Array<{ title?: string; url?: string; snippet?: string }>;
  };
  const results = Array.isArray(data.results) ? data.results.slice(0, 8) : [];
  const lines = results.map((r, i) => {
    const link = typeof r.url === "string" ? r.url : "";
    return `${i + 1}. ${r.title ?? link}\n${r.snippet ?? ""}\n${link}`;
  });
  const sources = results
    .map((r) => (typeof r.url === "string" ? r.url : ""))
    .filter(Boolean);
  return { text: lines.join("\n\n") || "search.no_results", sources };
}

export async function runSlashCommand(
  name: SlashCommandName,
  arg: string,
  ctx: BrokerContext,
): Promise<BrokerResult> {
  const callId = `call-${uuidv4()}`;
  if (name === "help") {
    return {
      refused: false,
      callId,
      command: name,
      text:
        "/help /skills /mcp /tools /search <query> " +
        "/image <prompt> /remember <fact> /forget <fact>",
    };
  }
  if (name === "skills" || name === "mcp" || name === "tools") {
    return { refused: false, callId, command: name, text: describeCatalog(ctx, name) };
  }
  if (name === "remember" || name === "forget") {
    if (!canUseMemoryTool(ctx.character)) {
      return { refused: true, callId, command: name, text: "memory.refused" };
    }
    const fact = arg.trim().slice(0, 2000);
    if (!fact) return { refused: true, callId, command: name, text: "memory.empty_fact" };
    if (name === "remember") ctx.remember?.(fact);
    else ctx.forget?.(fact);
    return { refused: false, callId, command: name, text: `memory.ok:${fact}` };
  }
  if (name === "image") {
    if (!canUseImageTool(ctx.character)) {
      return { refused: true, callId, command: name, text: "image.refused" };
    }
    if (!ctx.requestImage) {
      return { refused: true, callId, command: name, text: "image.unavailable" };
    }
    const out = await ctx.requestImage(arg);
    return { refused: false, callId, command: name, text: frameToolResult("image", out) };
  }
  if (name === "search") {
    try {
      const { text, sources } = await runSearch(arg, ctx);
      return { refused: false, callId, command: name, text, sources };
    } catch (err) {
      const msg = err instanceof Error ? err.message : "search.failed";
      const refused = msg.includes("refused");
      return { refused, callId, command: name, text: msg };
    }
  }
  return { refused: true, callId, command: name, text: "unknown_command" };
}

export function tryLocalCalculator(arg: string): string {
  return calcExpression(arg);
}
