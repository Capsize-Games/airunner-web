import { completeDirectChatOnce } from "./directChatHttp";
import {
  retrieveFactsWithEmbeddings,
  retrieveRelevantFacts,
} from "./memoryEmbeddings";
import { KEY_SUMMARIZER_BACKOFF } from "./storageKeys";
import type { LocalProviderConfig } from "./types";

export { retrieveFactsWithEmbeddings, retrieveRelevantFacts };

const BASE_BACKOFF_MS = 30 * 1000;
const MAX_BACKOFF_MS = 30 * 60 * 1000;

interface BackoffState {
  until: number;
  failures: number;
}

export interface OverflowFold {
  summary: string;
  sourceIds: string[];
  keptIds: string[];
}

/** Pure fold: oldest turns compress into summary text, newest stay whole. */
export function foldOverflowTurns(params: {
  turns: Array<{ id: string; role: string; text: string }>;
  keepRecent: number;
  existingSummary?: string;
}): OverflowFold {
  const { turns, keepRecent } = params;
  const keep = Math.max(1, keepRecent);
  const overflow = turns.slice(0, Math.max(0, turns.length - keep));
  const kept = turns.slice(Math.max(0, turns.length - keep));
  const parts: string[] = [];
  if ((params.existingSummary ?? "").trim()) {
    parts.push((params.existingSummary ?? "").trim());
  }
  for (const turn of overflow) {
    const snippet = turn.text.trim().slice(0, 280);
    if (snippet) parts.push(`${turn.role}: ${snippet}`);
  }
  return {
    summary: parts.join("\n").slice(0, 8000),
    sourceIds: overflow.map((t) => t.id),
    keptIds: kept.map((t) => t.id),
  };
}

function readBackoff(): BackoffState {
  try {
    const raw = window.localStorage.getItem(KEY_SUMMARIZER_BACKOFF);
    if (!raw) return { until: 0, failures: 0 };
    const parsed = JSON.parse(raw) as Partial<BackoffState>;
    if (typeof parsed === "number") {
      return { until: parsed, failures: 1 };
    }
    return {
      until: Number(parsed.until ?? 0) || 0,
      failures: Number(parsed.failures ?? 0) || 0,
    };
  } catch {
    return { until: 0, failures: 0 };
  }
}

function recordBackoffFailure(): number {
  const prev = readBackoff();
  const failures = prev.failures + 1;
  const delay = Math.min(MAX_BACKOFF_MS, BASE_BACKOFF_MS * 2 ** (failures - 1));
  const until = Date.now() + delay;
  try {
    window.localStorage.setItem(
      KEY_SUMMARIZER_BACKOFF,
      JSON.stringify({ until, failures }),
    );
  } catch {
    // Ignore storage exceptions.
  }
  return until;
}

function clearBackoff(): void {
  try {
    window.localStorage.removeItem(KEY_SUMMARIZER_BACKOFF);
  } catch {
    // Ignore storage exceptions.
  }
}

export interface SummaryRollupStatus {
  ok: boolean;
  summary: string | null;
  skipped?: boolean;
  error?: string;
  retryAt?: number;
}

export async function requestProviderSummaryWithStatus(params: {
  config: LocalProviderConfig;
  characterName: string;
  overflowText: string;
  signal?: AbortSignal;
}): Promise<SummaryRollupStatus> {
  const { config, characterName, overflowText } = params;
  if (config.autoSummarize !== true) {
    return { ok: false, summary: null, skipped: true };
  }
  const backoff = readBackoff();
  if (Date.now() < backoff.until) {
    return { ok: false, summary: null, skipped: true, retryAt: backoff.until };
  }
  const text = overflowText.trim().slice(0, 12_000);
  if (!text) return { ok: false, summary: null, skipped: true };
  try {
    const summary = await completeDirectChatOnce({
      config,
      modelOverride: (config.summarizerModel ?? "").trim() || undefined,
      maxTokens: 512,
      signal: params.signal,
      messages: [
        {
          role: "system",
          content:
            "Summarize the chat excerpt below into short durable facts " +
            `about the user and their relationship with ${characterName}. ` +
            "Return plain sentences, one per line, no preamble.",
        },
        { role: "user", content: text },
      ],
    });
    clearBackoff();
    return { ok: true, summary: summary.trim() || null };
  } catch (err) {
    const retryAt = recordBackoffFailure();
    return {
      ok: false,
      summary: null,
      error: err instanceof Error ? err.message : "Summarizer request failed.",
      retryAt,
    };
  }
}

export function requestProviderSummary(params: {
  config: LocalProviderConfig;
  characterName: string;
  overflowText: string;
  signal?: AbortSignal;
}): Promise<string | null> {
  return requestProviderSummaryWithStatus(params).then((res) => res.summary);
}

/**
 * Extract durable per-character facts during a summary rollup pass.
 * Strictly gated by `config.autoSummarize === true`.
 */
export async function extractDurableFacts(params: {
  config: LocalProviderConfig;
  characterName: string;
  overflowText: string;
  existingFacts?: string[];
  signal?: AbortSignal;
}): Promise<{
  ok: boolean;
  facts: string[];
  skipped?: boolean;
  error?: string;
  retryAt?: number;
}> {
  if (params.config.autoSummarize !== true) {
    return { ok: false, facts: [], skipped: true };
  }
  const backoff = readBackoff();
  if (Date.now() < backoff.until) {
    return { ok: false, facts: [], skipped: true, retryAt: backoff.until };
  }
  const text = params.overflowText.trim().slice(0, 12_000);
  if (!text) return { ok: false, facts: [], skipped: true };
  const existing = new Set(
    (params.existingFacts ?? []).map((f) => f.trim().toLowerCase()),
  );
  try {
    const raw = await completeDirectChatOnce({
      config: params.config,
      modelOverride: (params.config.summarizerModel ?? "").trim() || undefined,
      maxTokens: 256,
      signal: params.signal,
      messages: [
        {
          role: "system",
          content:
            `Extract up to 5 durable personal facts about the user or ` +
            `their relationship with ${params.characterName}. ` +
            "Return one short plain sentence per line, no bullets or preamble.",
        },
        { role: "user", content: text },
      ],
    });
    clearBackoff();
    const facts = raw
      .split(/\r?\n/)
      .map((line) => line.replace(/^[-*\d.)\s]+/, "").trim())
      .filter((line) => line.length >= 4 && !existing.has(line.toLowerCase()))
      .slice(0, 5);
    return { ok: true, facts };
  } catch (err) {
    const retryAt = recordBackoffFailure();
    return {
      ok: false,
      facts: [],
      error: err instanceof Error ? err.message : "Fact extraction failed.",
      retryAt,
    };
  }
}
