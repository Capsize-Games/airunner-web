import { assembleContext } from "./contextAssembler";
import {
  addFact,
  getThreadSummary,
  listFacts,
  saveThreadSummaryAsync,
} from "./memory";
import {
  extractDurableFacts,
  foldOverflowTurns,
  requestProviderSummaryWithStatus,
  retrieveFactsWithEmbeddings,
  retrieveRelevantFacts,
} from "./memoryRollup";
import { messageText } from "./types";
import type {
  LocalCharacter,
  LocalMessage,
  LocalProviderConfig,
} from "./types";

/** Facts + summary + budget-aware window for the next provider call. */
export function buildAssembledContext(params: {
  character: LocalCharacter;
  history: LocalMessage[];
  provider: LocalProviderConfig;
  persona?: string;
  charsPerToken?: number;
}): ReturnType<typeof assembleContext> {
  const { character, history, provider } = params;
  const facts = listFacts(character.id);
  const pinnedFacts = facts.filter((f) => f.pinned).map((f) => f.text);
  const lastUser = [...history].reverse().find((m) => m.role === "user" && !m.deletedAt);
  const retrieved = retrieveRelevantFacts(
    lastUser ? messageText(lastUser) : "",
    facts.filter((f) => !f.pinned),
    5,
  ).map((f) => f.text);
  const summary = getThreadSummary(character.id, character.id);
  return assembleContext({
    character,
    history,
    persona: params.persona,
    pinnedFacts,
    retrievedFacts: retrieved,
    summary: summary?.summary,
    modelId: provider.model,
    capabilities: provider.capabilitiesCache,
    contextOverride: provider.contextLengthOverride || undefined,
    charsPerToken: params.charsPerToken,
  });
}

/** Async context assembly supporting opt-in embedding similarity retrieval. */
export async function buildAssembledContextAsync(params: {
  character: LocalCharacter;
  history: LocalMessage[];
  provider: LocalProviderConfig;
  persona?: string;
  charsPerToken?: number;
  embedder?: (texts: string[]) => Promise<number[][]>;
}): Promise<ReturnType<typeof assembleContext>> {
  const { character, history, provider } = params;
  const facts = listFacts(character.id);
  const pinnedFacts = facts.filter((f) => f.pinned).map((f) => f.text);
  const lastUser = [...history].reverse().find((m) => m.role === "user" && !m.deletedAt);
  const retrieved = (
    await retrieveFactsWithEmbeddings({
      query: lastUser ? messageText(lastUser) : "",
      facts: facts.filter((f) => !f.pinned),
      embeddingsMode: provider.embeddingsMode,
      embedder: params.embedder,
      limit: 5,
    })
  ).map((f) => f.text);
  const summary = getThreadSummary(character.id, character.id);
  return assembleContext({
    character,
    history,
    persona: params.persona,
    pinnedFacts,
    retrievedFacts: retrieved,
    summary: summary?.summary,
    modelId: provider.model,
    capabilities: provider.capabilitiesCache,
    contextOverride: provider.contextLengthOverride || undefined,
    charsPerToken: params.charsPerToken,
  });
}

export interface RollingSummaryResult {
  ok: boolean;
  error?: string;
  extractedCount?: number;
}

/** Rolling summary + gated auto fact extraction; surfaces errors cleanly. */
export async function persistRollingSummary(params: {
  character: LocalCharacter;
  finalHistory: LocalMessage[];
  provider: LocalProviderConfig;
}): Promise<RollingSummaryResult> {
  const { character, finalHistory, provider } = params;
  try {
    const active = finalHistory.filter((m) => !m.deletedAt);
    if (active.length <= 60) return { ok: true, extractedCount: 0 };
    const turns = active.map((m) => ({
      id: m.id,
      role: m.role,
      text: messageText(m),
    }));
    const fold = foldOverflowTurns({ turns, keepRecent: 40 });
    if (fold.sourceIds.length === 0) return { ok: true, extractedCount: 0 };
    const overflowText = turns
      .filter((turn) => fold.sourceIds.includes(turn.id))
      .map((turn) => `${turn.role}: ${turn.text}`)
      .join("\n");

    const summaryRes = await requestProviderSummaryWithStatus({
      config: provider,
      characterName: character.name,
      overflowText,
    });
    await saveThreadSummaryAsync({
      characterId: character.id,
      threadKey: character.id,
      summary: summaryRes.summary ?? fold.summary,
      sourceMessageIds: fold.sourceIds,
      updatedAt: new Date().toISOString(),
    });

    if (provider.autoSummarize !== true) {
      return { ok: true, extractedCount: 0 };
    }
    if (!summaryRes.ok && summaryRes.error) {
      return { ok: false, error: summaryRes.error, extractedCount: 0 };
    }
    const existing = listFacts(character.id).map((f) => f.text);
    const factRes = await extractDurableFacts({
      config: provider,
      characterName: character.name,
      overflowText,
      existingFacts: existing,
    });
    let extractedCount = 0;
    for (const fact of factRes.facts) {
      addFact(character.id, fact);
      extractedCount += 1;
    }
    if (!factRes.ok && factRes.error) {
      return { ok: false, error: factRes.error, extractedCount };
    }
    return { ok: true, extractedCount };
  } catch (err) {
    return {
      ok: false,
      error: err instanceof Error ? err.message : "Summary rollup failed.",
      extractedCount: 0,
    };
  }
}
