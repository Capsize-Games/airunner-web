/**
 * Browser-safe ToolBroker (issue #21).
 * Offline-safe local utilities run with zero network. Networked /search
 * goes ONLY to an explicitly user-configured CORS-enabled endpoint or a
 * connected local proxy (server-side SSRF guards apply there).
 * Discovery is read-only and never exposes secrets.
 */

import { evaluateArithmetic } from "./calcParser";
import {
  frameToolResult,
  makeToolParts,
  validateSearchEndpointUrl,
} from "./fetchGuard";
import {
  canUseImageTool,
  canUseMemoryTool,
  canUseNetworkedTool,
  type CharacterLike,
  type SlashCommandName,
} from "./tools";
import type { MessagePart } from "./types";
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
  nowFn?: () => Date;
}

export interface BrokerResult {
  refused: boolean;
  text: string;
  sources?: string[];
  callId: string;
  command: SlashCommandName | "help-alias";
  parts: MessagePart[];
}

function buildResult(
  callId: string,
  command: SlashCommandName,
  arg: string,
  opts: { refused: boolean; text: string; sources?: string[] },
): BrokerResult {
  const { call, result } = makeToolParts(
    callId,
    command,
    arg,
    opts.text,
    opts.sources,
    opts.refused ? opts.text : undefined,
  );
  return {
    refused: opts.refused,
    text: opts.text,
    ...(opts.sources?.length ? { sources: opts.sources } : {}),
    callId,
    command,
    parts: [call, result],
  };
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

function formatLocalTime(now: Date): string {
  const iso = now.toISOString();
  try {
    const local = now.toLocaleString(undefined, {
      dateStyle: "medium",
      timeStyle: "medium",
    });
    return `${local} (${iso})`;
  } catch {
    return iso;
  }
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
  const rawTarget = endpoint || `${proxy.replace(/\/+$/, "")}/search`;
  const validated = validateSearchEndpointUrl(rawTarget);
  const reqUrl = new URL(validated);
  reqUrl.searchParams.set("q", query);
  const fetchImpl = ctx.fetchFn ?? fetch;
  let res: Response;
  try {
    res = await fetchImpl(reqUrl.toString(), { method: "GET" });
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
  const body = lines.join("\n\n") || "search.no_results";
  return { text: frameToolResult("search", body), sources };
}

export async function runSlashCommand(
  name: SlashCommandName,
  arg: string,
  ctx: BrokerContext,
): Promise<BrokerResult> {
  const callId = `call-${uuidv4()}`;
  if (name === "help") {
    return buildResult(callId, name, arg, {
      refused: false,
      text:
        "/help /skills /mcp /tools /time /search <query> " +
        "/image <prompt> /remember <fact> /forget <fact>",
    });
  }
  if (name === "time") {
    const now = ctx.nowFn ? ctx.nowFn() : new Date();
    return buildResult(callId, name, arg, {
      refused: false,
      text: formatLocalTime(now),
    });
  }
  if (name === "skills" || name === "mcp" || name === "tools") {
    return buildResult(callId, name, arg, {
      refused: false,
      text: describeCatalog(ctx, name),
    });
  }
  if (name === "remember" || name === "forget") {
    if (!canUseMemoryTool(ctx.character)) {
      return buildResult(callId, name, arg, {
        refused: true,
        text: "memory.refused",
      });
    }
    const fact = arg.trim().slice(0, 2000);
    if (!fact) {
      return buildResult(callId, name, arg, {
        refused: true,
        text: "memory.empty_fact",
      });
    }
    if (name === "remember") ctx.remember?.(fact);
    else ctx.forget?.(fact);
    return buildResult(callId, name, arg, {
      refused: false,
      text: `memory.ok:${fact}`,
    });
  }
  if (name === "image") {
    if (!canUseImageTool(ctx.character)) {
      return buildResult(callId, name, arg, {
        refused: true,
        text: "image.refused",
      });
    }
    if (!ctx.requestImage) {
      return buildResult(callId, name, arg, {
        refused: true,
        text: "image.unavailable",
      });
    }
    const out = await ctx.requestImage(arg);
    return buildResult(callId, name, arg, {
      refused: false,
      text: frameToolResult("image", out),
    });
  }
  if (name === "search") {
    try {
      const { text, sources } = await runSearch(arg, ctx);
      return buildResult(callId, name, arg, { refused: false, text, sources });
    } catch (err) {
      const msg = err instanceof Error ? err.message : "search.failed";
      const refused = msg.includes("refused");
      return buildResult(callId, name, arg, { refused, text: msg });
    }
  }
  return buildResult(callId, name, arg, {
    refused: true,
    text: "unknown_command",
  });
}

export function tryLocalCalculator(arg: string): string {
  return String(evaluateArithmetic(arg));
}
