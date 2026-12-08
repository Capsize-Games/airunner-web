import type { MessageUsage } from "./types";

export interface ReasoningStreamState {
  content: string;
  reasoning: string;
}

export interface ReasoningStreamParser {
  push: (chunk: { text?: string; reasoning?: string }) => ReasoningStreamState;
  flush: () => ReasoningStreamState;
}

const OPEN_TAG = "<think>";
const CLOSE_TAG = "</think>";

function partialTagSuffixLen(buf: string, tag: string): number {
  const maxCheck = Math.min(tag.length - 1, buf.length);
  for (let len = maxCheck; len >= 1; len -= 1) {
    if (buf.endsWith(tag.slice(0, len))) return len;
  }
  return 0;
}

/**
 * Stateful SSE stream parser for `<think>...</think>` blocks split across
 * arbitrary chunks plus structured `reasoning` / `reasoning_content` deltas.
 * Uses zero regex lookbehind for Safari 15 compatibility.
 */
export function createReasoningStreamParser(): ReasoningStreamParser {
  let inThink = false;
  let pending = "";
  let content = "";
  let reasoning = "";

  const drain = (): void => {
    while (pending.length > 0) {
      if (!inThink) {
        const idx = pending.indexOf(OPEN_TAG);
        if (idx >= 0) {
          content += pending.slice(0, idx);
          pending = pending.slice(idx + OPEN_TAG.length);
          inThink = true;
          continue;
        }
        const hold = partialTagSuffixLen(pending, OPEN_TAG);
        const safeLen = pending.length - hold;
        if (safeLen > 0) {
          content += pending.slice(0, safeLen);
          pending = pending.slice(safeLen);
        }
        break;
      }
      const idx = pending.indexOf(CLOSE_TAG);
      if (idx >= 0) {
        reasoning += pending.slice(0, idx);
        pending = pending.slice(idx + CLOSE_TAG.length);
        inThink = false;
        continue;
      }
      const hold = partialTagSuffixLen(pending, CLOSE_TAG);
      const safeLen = pending.length - hold;
      if (safeLen > 0) {
        reasoning += pending.slice(0, safeLen);
        pending = pending.slice(safeLen);
      }
      break;
    }
  };

  return {
    push(chunk) {
      if (chunk.reasoning) reasoning += chunk.reasoning;
      if (chunk.text) {
        pending += chunk.text;
        drain();
      }
      return { content, reasoning };
    },
    flush() {
      if (pending.length > 0) {
        if (inThink) reasoning += pending;
        else content += pending;
        pending = "";
      }
      return {
        content: content.trim(),
        reasoning: reasoning.trim(),
      };
    },
  };
}

export function splitReasoningContent(raw: string): {
  reasoning: string;
  clean: string;
} {
  if (!raw) return { reasoning: "", clean: "" };
  const parser = createReasoningStreamParser();
  parser.push({ text: raw });
  const flushed = parser.flush();
  return { reasoning: flushed.reasoning, clean: flushed.content };
}

export function extractUsage(
  raw: { prompt_tokens?: unknown; completion_tokens?: unknown } | undefined,
): MessageUsage | undefined {
  if (!raw || typeof raw !== "object") return undefined;
  const p = raw.prompt_tokens;
  const c = raw.completion_tokens;
  const hasP = typeof p === "number" && Number.isFinite(p);
  const hasC = typeof c === "number" && Number.isFinite(c);
  if (!hasP && !hasC) return undefined;
  return {
    promptTokens: hasP ? p : 0,
    completionTokens: hasC ? c : 0,
  };
}

export function parseDeltaChunk(line: string): {
  text: string;
  reasoning: string;
  done: boolean;
  usage?: MessageUsage;
} {
  const empty = { text: "", reasoning: "", done: false };
  const trimmed = line.trim();
  if (!trimmed.startsWith("data:")) return empty;
  const payload = trimmed.slice(5).trim();
  if (!payload) return empty;
  if (payload === "[DONE]") return { text: "", reasoning: "", done: true };
  try {
    const json = JSON.parse(payload) as {
      error?: { message?: string };
      usage?: { prompt_tokens?: unknown; completion_tokens?: unknown };
      choices?: Array<{
        delta?: {
          content?: string;
          reasoning?: string;
          reasoning_content?: string;
        };
        message?: {
          content?: string;
          reasoning?: string;
          reasoning_content?: string;
        };
      }>;
    };
    if (json.error?.message) throw new Error(json.error.message);
    const delta = json.choices?.[0]?.delta ?? json.choices?.[0]?.message;
    const usage = extractUsage(json.usage);
    return {
      text: delta?.content ?? "",
      reasoning: delta?.reasoning ?? delta?.reasoning_content ?? "",
      done: false,
      ...(usage ? { usage } : {}),
    };
  } catch (err) {
    if (err instanceof Error && !err.message.includes("JSON")) throw err;
    return empty;
  }
}
