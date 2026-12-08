import {
  deleteSummaryRecordsByCharacter,
  listSummaryRecords,
  localDbExists,
  putSummaryRecord,
  replaceSummaryRecords,
} from "./idb";
import { KEY_SUMMARIES, readStorageJson } from "./storageKeys";
import type { ThreadSummary } from "./types";

let summariesCache: ThreadSummary[] = [];
let legacySeeded = false;

function removeKey(key: string): void {
  try {
    window.localStorage.removeItem(key);
  } catch {
    // Ignore storage unavailability.
  }
}

function seedLegacy(): void {
  if (legacySeeded) return;
  legacySeeded = true;
  const legacy = readStorageJson<ThreadSummary[]>(KEY_SUMMARIES, []);
  if (Array.isArray(legacy) && legacy.length > 0 && summariesCache.length === 0) {
    summariesCache = legacy;
  }
}

export function clearSummaryMirror(): void {
  summariesCache = [];
  legacySeeded = false;
}

export async function hydrateSummariesFromIDB(): Promise<void> {
  if (typeof indexedDB === "undefined") return;
  const legacy = readStorageJson<ThreadSummary[]>(KEY_SUMMARIES, []);
  const hasLegacy = Array.isArray(legacy) && legacy.length > 0;
  if ((await localDbExists()) === false && !hasLegacy) {
    summariesCache = [];
    legacySeeded = true;
    return;
  }
  const dbRows = await listSummaryRecords();
  const keyOf = (s: ThreadSummary) => `${s.characterId}::${s.threadKey}`;
  const map = new Map<string, ThreadSummary>();
  for (const s of dbRows) map.set(keyOf(s), s);
  if (Array.isArray(legacy)) {
    for (const s of legacy) {
      if (!map.has(keyOf(s))) {
        map.set(keyOf(s), s);
        await putSummaryRecord(s);
      }
    }
    if (legacy.length > 0) removeKey(KEY_SUMMARIES);
  }
  for (const s of summariesCache) {
    if (!map.has(keyOf(s))) {
      map.set(keyOf(s), s);
      await putSummaryRecord(s);
    }
  }
  summariesCache = [...map.values()];
  legacySeeded = true;
}

export async function loadAllSummaries(): Promise<ThreadSummary[]> {
  await hydrateSummariesFromIDB();
  return [...summariesCache];
}

export function readAllSummaries(): ThreadSummary[] {
  seedLegacy();
  return [...summariesCache];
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
  seedLegacy();
  const rest = summariesCache.filter(
    (s) =>
      !(s.characterId === entry.characterId && s.threadKey === entry.threadKey),
  );
  summariesCache = [...rest, entry];
  if (typeof indexedDB !== "undefined") {
    void putSummaryRecord(entry).catch(() => {});
  }
}

export async function saveThreadSummaryAsync(entry: ThreadSummary): Promise<void> {
  saveThreadSummary(entry);
  if (typeof indexedDB !== "undefined") await putSummaryRecord(entry);
}

export function deleteCharacterSummaries(characterId: string): void {
  seedLegacy();
  summariesCache = summariesCache.filter((s) => s.characterId !== characterId);
  if (typeof indexedDB !== "undefined") {
    void deleteSummaryRecordsByCharacter(characterId).catch(() => {});
  }
}

export async function replaceAllSummaries(
  entries: ThreadSummary[],
): Promise<void> {
  summariesCache = [...entries];
  legacySeeded = true;
  removeKey(KEY_SUMMARIES);
  if (typeof indexedDB !== "undefined") {
    await replaceSummaryRecords(entries);
  }
}
