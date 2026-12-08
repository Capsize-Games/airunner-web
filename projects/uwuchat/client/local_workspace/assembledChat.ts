import { assembleContext } from "./contextAssembler";
import { getThreadSummary, listFacts, saveThreadSummary } from "./memory";
import { messageText } from "./types";
import {
  foldOverflowTurns,
  requestProviderSummary,
  retrieveRelevantFacts,
} from "./memoryRollup";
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
}): ReturnType<typeof assembleContext> {
  const { character, history, provider } = params;
  const facts = listFacts(character.id);
  const pinnedFacts = facts.filter((f) => f.pinned).map((f) => f.text);
  const lastUser = [...history].reverse().find((m) => m.role === "user");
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
  });
}

/** Best-effort rolling summary; history is never mutated on failure. */
export function persistRollingSummary(params: {
  character: LocalCharacter;
  finalHistory: LocalMessage[];
  provider: LocalProviderConfig;
}): void {
  const { character, finalHistory, provider } = params;
  try {
    if (finalHistory.length <= 60) return;
    const turns = finalHistory.map((m) => ({
      id: m.id,
      role: m.role,
      text: messageText(m),
    }));
    const fold = foldOverflowTurns({ turns, keepRecent: 40 });
    if (fold.sourceIds.length === 0) return;
    const overflowText = turns
      .filter((turn) => fold.sourceIds.includes(turn.id))
      .map((turn) => `${turn.role}: ${turn.text}`)
      .join("\n");
    void requestProviderSummary({
      config: provider,
      characterName: character.name,
      overflowText,
    })
      .then((providerSummary) =>
        saveThreadSummary({
          characterId: character.id,
          threadKey: character.id,
          summary: providerSummary ?? fold.summary,
          sourceMessageIds: fold.sourceIds,
          updatedAt: new Date().toISOString(),
        }),
      )
      .catch(() => {});
  } catch {
    // Summary persistence is best-effort; history stays intact.
  }
}
