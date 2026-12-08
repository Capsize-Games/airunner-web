import type { MemoryFact, ThreadSummary } from "./types";

const MAX_IMPORT_FACTS = 5000;
const MAX_IMPORT_SUMMARIES = 1000;

function safeId(raw: unknown, prefix: string, idx: number): string {
  const candidate = typeof raw === "string" ? raw.trim() : "";
  if (!candidate || candidate.length > 96) {
    return `${prefix}-${idx}-${Date.now()}`;
  }
  return candidate;
}

export function sanitizeFacts(raw: unknown): MemoryFact[] {
  if (!Array.isArray(raw)) return [];
  const out: MemoryFact[] = [];
  raw.slice(0, MAX_IMPORT_FACTS).forEach((entry, idx) => {
    if (!entry || typeof entry !== "object" || Array.isArray(entry)) return;
    const rec = entry as Record<string, unknown>;
    if (typeof rec.text !== "string" || !rec.text.trim()) return;
    if (typeof rec.characterId !== "string" || !rec.characterId.trim()) return;
    out.push({
      id: safeId(rec.id, "fact", idx),
      characterId: String(rec.characterId).slice(0, 96),
      text: rec.text.slice(0, 2000),
      pinned: rec.pinned === true,
      createdAt:
        typeof rec.createdAt === "string" && rec.createdAt
          ? rec.createdAt
          : new Date().toISOString(),
      updatedAt:
        typeof rec.updatedAt === "string" && rec.updatedAt
          ? rec.updatedAt
          : new Date().toISOString(),
    });
  });
  return out;
}

export function sanitizeSummaries(raw: unknown): ThreadSummary[] {
  if (!Array.isArray(raw)) return [];
  const out: ThreadSummary[] = [];
  for (const entry of raw.slice(0, MAX_IMPORT_SUMMARIES)) {
    if (!entry || typeof entry !== "object" || Array.isArray(entry)) continue;
    const rec = entry as Record<string, unknown>;
    if (typeof rec.characterId !== "string" || !rec.characterId) continue;
    out.push({
      characterId: String(rec.characterId).slice(0, 96),
      threadKey: typeof rec.threadKey === "string" ? rec.threadKey : "default",
      summary:
        typeof rec.summary === "string" ? rec.summary.slice(0, 8000) : "",
      sourceMessageIds: Array.isArray(rec.sourceMessageIds)
        ? rec.sourceMessageIds.filter(
            (id): id is string => typeof id === "string",
          )
        : [],
      updatedAt:
        typeof rec.updatedAt === "string" && rec.updatedAt
          ? rec.updatedAt
          : new Date().toISOString(),
    });
  }
  return out;
}
