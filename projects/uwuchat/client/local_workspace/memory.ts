import {
  deleteMemoryRecord,
  deleteMemoryRecordsByCharacter,
  listMemoryRecords,
  localDbExists,
  putMemoryRecord,
  replaceMemoryRecords,
} from "./idb";
import {
  clearSummaryMirror,
  deleteCharacterSummaries,
  getThreadSummary,
  hydrateSummariesFromIDB,
  loadAllSummaries,
  readAllSummaries,
  replaceAllSummaries,
  saveThreadSummary,
  saveThreadSummaryAsync,
} from "./memorySummaries";
import { KEY_MEMORIES, KEY_SUMMARIES, readStorageJson } from "./storageKeys";
import type { MemoryFact, ThreadSummary } from "./types";

export type { MemoryFact, ThreadSummary };
export {
  KEY_MEMORIES,
  KEY_SUMMARIES,
  deleteCharacterSummaries,
  getThreadSummary,
  loadAllSummaries,
  readAllSummaries,
  replaceAllSummaries,
  saveThreadSummary,
  saveThreadSummaryAsync,
};

const MAX_FACT_CHARS = 2000;
const MAX_FACTS_PER_CHARACTER = 500;

let factsCache: MemoryFact[] = [];
let legacySeeded = false;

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

function cleanFactText(text: string): string {
  return text.trim().slice(0, MAX_FACT_CHARS);
}

function removeStorageKey(key: string): void {
  try {
    window.localStorage.removeItem(key);
  } catch {
    // Ignore storage unavailability.
  }
}

function ensureLegacySeedSync(): void {
  if (legacySeeded) return;
  legacySeeded = true;
  const legacyFacts = readStorageJson<MemoryFact[]>(KEY_MEMORIES, []);
  if (Array.isArray(legacyFacts) && legacyFacts.length > 0 && factsCache.length === 0) {
    factsCache = legacyFacts;
  }
}

function bg(task: Promise<unknown>): void {
  if (typeof indexedDB === "undefined") return;
  void task.catch(() => {});
}

export function clearMemoryMirror(): void {
  factsCache = [];
  legacySeeded = false;
  clearSummaryMirror();
}

export async function hydrateMemoryFromIDB(): Promise<void> {
  if (typeof indexedDB === "undefined") return;
  const legacyFacts = readStorageJson<MemoryFact[]>(KEY_MEMORIES, []);
  const hasLegacy = Array.isArray(legacyFacts) && legacyFacts.length > 0;
  if ((await localDbExists()) === false && !hasLegacy) {
    factsCache = [];
    legacySeeded = true;
  } else {
    const dbFacts = await listMemoryRecords();
    const factMap = new Map<string, MemoryFact>();
    for (const f of dbFacts) factMap.set(f.id, f);
    if (Array.isArray(legacyFacts)) {
      for (const f of legacyFacts) {
        if (!factMap.has(f.id)) {
          factMap.set(f.id, f);
          await putMemoryRecord(f);
        }
      }
      if (legacyFacts.length > 0) removeStorageKey(KEY_MEMORIES);
    }
    for (const f of factsCache) {
      if (!factMap.has(f.id)) {
        factMap.set(f.id, f);
        await putMemoryRecord(f);
      }
    }
    factsCache = [...factMap.values()];
    legacySeeded = true;
  }
  await hydrateSummariesFromIDB();
}

export async function loadAllFacts(): Promise<MemoryFact[]> {
  await hydrateMemoryFromIDB();
  return [...factsCache];
}

export function readAllFacts(): MemoryFact[] {
  ensureLegacySeedSync();
  return [...factsCache];
}

/** Facts are strictly partitioned: only this character's facts return. */
export function listFacts(characterId: string): MemoryFact[] {
  return readAllFacts().filter((f) => f.characterId === characterId);
}

export function addFact(characterId: string, text: string): MemoryFact {
  ensureLegacySeedSync();
  const clean = cleanFactText(text);
  if (!clean) throw new Error("Fact text is empty.");
  const mine = factsCache.filter((f) => f.characterId === characterId);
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
  factsCache = [...factsCache, fact];
  bg(putMemoryRecord(fact));
  return fact;
}

export async function addFactAsync(
  characterId: string,
  text: string,
): Promise<MemoryFact> {
  await hydrateMemoryFromIDB();
  const fact = addFact(characterId, text);
  if (typeof indexedDB !== "undefined") await putMemoryRecord(fact);
  return fact;
}

export function updateFactText(id: string, text: string): MemoryFact {
  ensureLegacySeedSync();
  const clean = cleanFactText(text);
  if (!clean) throw new Error("Fact text is empty.");
  const idx = factsCache.findIndex((f) => f.id === id);
  if (idx < 0) throw new Error("Fact not found.");
  const updated: MemoryFact = {
    ...factsCache[idx],
    text: clean,
    updatedAt: new Date().toISOString(),
  };
  factsCache = factsCache.map((f) => (f.id === id ? updated : f));
  bg(putMemoryRecord(updated));
  return updated;
}

export function setFactPinned(id: string, pinned: boolean): void {
  ensureLegacySeedSync();
  const target = factsCache.find((f) => f.id === id);
  if (!target) throw new Error("Fact not found.");
  const updated: MemoryFact = {
    ...target,
    pinned,
    updatedAt: new Date().toISOString(),
  };
  factsCache = factsCache.map((f) => (f.id === id ? updated : f));
  bg(putMemoryRecord(updated));
}

export function deleteFact(id: string): void {
  ensureLegacySeedSync();
  factsCache = factsCache.filter((f) => f.id !== id);
  bg(deleteMemoryRecord(id));
}

export function deleteCharacterFacts(characterId: string): void {
  ensureLegacySeedSync();
  factsCache = factsCache.filter((f) => f.characterId !== characterId);
  bg(deleteMemoryRecordsByCharacter(characterId));
}

export async function replaceAllFacts(facts: MemoryFact[]): Promise<void> {
  factsCache = [...facts];
  legacySeeded = true;
  removeStorageKey(KEY_MEMORIES);
  if (typeof indexedDB !== "undefined") {
    await replaceMemoryRecords(facts);
  }
}
