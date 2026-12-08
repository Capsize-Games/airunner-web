import { cosineSimilarity } from "./contextAssembler";
import type { LocalProviderConfig, MemoryFact } from "./types";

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

/**
 * Opt-in semantic similarity retrieval hook gated by `embeddingsMode`.
 * When `embeddingsMode` is `"none"` or absent, performs zero network calls
 * and falls back to local keyword retrieval.
 */
export async function retrieveFactsWithEmbeddings(params: {
  query: string;
  facts: MemoryFact[];
  embeddingsMode?: LocalProviderConfig["embeddingsMode"];
  embedder?: (texts: string[]) => Promise<number[][]>;
  limit?: number;
}): Promise<MemoryFact[]> {
  const limit = Math.max(1, params.limit ?? 5);
  if (
    !params.embeddingsMode ||
    params.embeddingsMode === "none" ||
    !params.embedder ||
    !params.query.trim() ||
    params.facts.length === 0
  ) {
    return retrieveRelevantFacts(params.query, params.facts, limit);
  }
  try {
    const vectors = await params.embedder([
      params.query,
      ...params.facts.map((f) => f.text),
    ]);
    const queryVec = vectors[0];
    if (!queryVec || vectors.length < params.facts.length + 1) {
      return retrieveRelevantFacts(params.query, params.facts, limit);
    }
    return params.facts
      .map((fact, i) => ({
        fact,
        score:
          cosineSimilarity(queryVec, vectors[i + 1] ?? []) +
          (fact.pinned ? 0.05 : 0),
      }))
      .filter((s) => s.score > 0)
      .sort((a, b) => b.score - a.score)
      .slice(0, limit)
      .map((s) => s.fact);
  } catch {
    return retrieveRelevantFacts(params.query, params.facts, limit);
  }
}
