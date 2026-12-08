import { completeDirectChatOnce } from "./directChatHttp";
import type { LocalProviderConfig, MemoryFact } from "./types";

const KEY_SUMMARIZER_BACKOFF = "uwuchat_local_v1_summarizer_backoff";
const SUMMARY_BACKOFF_MS = 5 * 60 * 1000;

function tokenize(text: string): string[] {
  return text
    .toLowerCase()
    .split(/[^a-z0-9\u00e0-\u024f\u1e00-\u1eff]+/u)
    .filter((w) => w.length > 2);
}

/** Local keyword retrieval; embeddings only behind an explicit opt-in (#17). */
export function retrieveRelevantFacts(
  query: string,
  facts: MemoryFact[],
  limit = 5,
): MemoryFact[] {
  const terms = new Set(tokenize(query));
  if (terms.size === 0 || facts.length === 0) return [];
  const scored = facts.map((fact) => {
    const words = new Set(tokenize(fact.text));
    let score = 0;
    for (const term of terms) {
      if (words.has(term)) score += 1;
    }
    return { fact, score: score + (fact.pinned ? 0.5 : 0) };
  });
  return scored
    .filter((s) => s.score > 0)
    .sort((a, b) => b.score - a.score)
    .slice(0, Math.max(1, limit))
    .map((s) => s.fact);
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

function backoffUntil(): number {
  try {
    return Number(window.localStorage.getItem(KEY_SUMMARIZER_BACKOFF) ?? 0);
  } catch {
    return 0;
  }
}

/**
 * Provider summarization guarded by explicit BYOK opt-in. Returns null
 * without any network call when disabled, in backoff, or on failure.
 */
export function requestProviderSummary(params: {
  config: LocalProviderConfig;
  characterName: string;
  overflowText: string;
  signal?: AbortSignal;
}): Promise<string | null> {
  const { config, characterName, overflowText } = params;
  if (!config.autoSummarize) return Promise.resolve(null);
  if (Date.now() < backoffUntil()) return Promise.resolve(null);
  const text = overflowText.trim().slice(0, 12_000);
  if (!text) return Promise.resolve(null);
  return completeDirectChatOnce({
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
  })
    .then((summary) => summary.trim() || null)
    .catch(() => {
      try {
        window.localStorage.setItem(
          KEY_SUMMARIZER_BACKOFF,
          String(Date.now() + SUMMARY_BACKOFF_MS),
        );
      } catch {
        // Ignore storage exceptions.
      }
      return null;
    });
}
