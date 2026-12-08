import type { MemoryFact, ThreadSummary } from "./types";

export type { MemoryFact, ThreadSummary };

export const KEY_MEMORIES = "uwuchat_local_v1_memories";
export const KEY_SUMMARIES = "uwuchat_local_v1_summaries";

const MAX_FACT_CHARS = 2000;
const MAX_FACTS_PER_CHARACTER = 500;

/** Safari 15 / non-secure-context safe id (no crypto.randomUUID). */
export function newLocalId(prefix: string): string {
  const rand = (() => {
    try {
      const buf = new Uint32Array(2);
      crypto.getRandomValues(buf);
      return `${buf[0].toString(36)}${buf[1].toString(36)}`;
    } catch {
      return Math.random().toString(36).slice(2, 10);
    }
  })();
  return `${prefix}-${Date.now().toString(36)}-${rand}`;
}

function readJson<T>(key: string, fallback: T): T {
  try {
    const raw = window.localStorage.getItem(key);
    if (!raw) return fallback;
    return JSON.parse(raw) as T;
  } catch {
    return fallback;
  }
}

function writeJson(key: string, value: unknown): void {
  try {
    window.localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Ignore quota/private-mode exceptions; callers keep in-memory state.
  }
}

function cleanFactText(text: string): string {
  return text.trim().slice(0, MAX_FACT_CHARS);
}

export function readAllFacts(): MemoryFact[] {
  const list = readJson<MemoryFact[]>(KEY_MEMORIES, []);
  return Array.isArray(list) ? list : [];
}

/** Facts are strictly partitioned: only this character's facts return. */
export function listFacts(characterId: string): MemoryFact[] {
  return readAllFacts().filter((f) => f.characterId === characterId);
}

export function addFact(characterId: string, text: string): MemoryFact {
  const clean = cleanFactText(text);
  if (!clean) throw new Error("Fact text is empty.");
  const existing = readAllFacts();
  const mine = existing.filter((f) => f.characterId === characterId);
  if (mine.length >= MAX_FACTS_PER_CHARACTER) {
    throw new Error("Fact limit reached for this character.");
  }
  const now = new Date().toISOString();
  const fact: MemoryFact = {
    id: newLocalId("fact"),
    characterId,
    text: clean,
    pinned: false,
    createdAt: now,
    updatedAt: now,
  };
  writeJson(KEY_MEMORIES, [...existing, fact]);
  return fact;
}

export function updateFactText(id: string, text: string): MemoryFact {
  const clean = cleanFactText(text);
  if (!clean) throw new Error("Fact text is empty.");
  const all = readAllFacts();
  const idx = all.findIndex((f) => f.id === id);
  if (idx < 0) throw new Error("Fact not found.");
  const updated: MemoryFact = {
    ...all[idx],
    text: clean,
    updatedAt: new Date().toISOString(),
  };
  writeJson(KEY_MEMORIES, all.map((f) => (f.id === id ? updated : f)));
  return updated;
}

export function setFactPinned(id: string, pinned: boolean): void {
  const all = readAllFacts();
  if (!all.some((f) => f.id === id)) throw new Error("Fact not found.");
  writeJson(
    KEY_MEMORIES,
    all.map((f) =>
      f.id === id ? { ...f, pinned, updatedAt: new Date().toISOString() } : f,
    ),
  );
}

export function deleteFact(id: string): void {
  writeJson(
    KEY_MEMORIES,
    readAllFacts().filter((f) => f.id !== id),
  );
}

export function deleteCharacterFacts(characterId: string): void {
  writeJson(
    KEY_MEMORIES,
    readAllFacts().filter((f) => f.characterId !== characterId),
  );
}

export function readAllSummaries(): ThreadSummary[] {
  const list = readJson<ThreadSummary[]>(KEY_SUMMARIES, []);
  return Array.isArray(list) ? list : [];
}

export function getThreadSummary(
  characterId: string,
  threadKey: string,
): ThreadSummary | null {
  return (
    readAllSummaries().find(
      (s) => s.characterId === characterId && s.threadKey === threadKey,
    ) ?? null
  );
}

export function saveThreadSummary(entry: ThreadSummary): void {
  const rest = readAllSummaries().filter(
    (s) =>
      !(s.characterId === entry.characterId && s.threadKey === entry.threadKey),
  );
  writeJson(KEY_SUMMARIES, [...rest, entry]);
}

export function deleteCharacterSummaries(characterId: string): void {
  writeJson(
    KEY_SUMMARIES,
    readAllSummaries().filter((s) => s.characterId !== characterId),
  );
}
