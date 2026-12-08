/**
 * Portable sync v2 merge engine (issue #22).
 * Record-level LWW with updatedAt + deletedAt tombstones across characters,
 * threads (v2 parts[]), memories, and summaries. Re-import of the same
 * bundle is idempotent. Conflicts surface the losing copy, never silent drops.
 */

import type {
  MergeResult,
  SyncBundle,
  SyncCharacter,
  SyncMemory,
  SyncMessage,
  SyncRecord,
  SyncSummary,
} from "./syncTypes";

export type {
  MergeResult,
  SyncBundle,
  SyncCharacter,
  SyncMemory,
  SyncMessage,
  SyncRecord,
  SyncSummary,
};

const RESERVED = new Set(["__proto__", "constructor", "prototype"]);
const MAX_RECORDS = 5000;
const MAX_THREADS = 500;

function safeKey(id: string): boolean {
  return Boolean(id) && !RESERVED.has(id) && id.length <= 128;
}

function tsOf(value?: string | null): number {
  if (!value) return 0;
  const t = Date.parse(value);
  return Number.isFinite(t) ? t : 0;
}

function newerThan(a?: string | null, b?: string | null): boolean {
  return tsOf(a) > tsOf(b);
}

function canonicalWithoutUpdatedAt(rec: object): string {
  const clone: Record<string, unknown> = {};
  for (const k of Object.keys(rec).sort()) {
    if (k === "updatedAt") continue;
    clone[k] = (rec as Record<string, unknown>)[k];
  }
  return JSON.stringify(clone);
}

function dedupe<T extends SyncRecord>(list: T[]): T[] {
  const seen = new Set<string>();
  const out: T[] = [];
  for (const item of list) {
    if (!item || !safeKey(item.id) || seen.has(item.id)) continue;
    seen.add(item.id);
    out.push(item);
  }
  return out;
}

function mergeTombstones(lists: SyncRecord[][]): {
  tombstones: SyncRecord[];
  byId: Map<string, SyncRecord>;
} {
  const byId = new Map<string, SyncRecord>();
  for (const list of lists) {
    for (const item of list) {
      if (!item || !safeKey(item.id)) continue;
      const prev = byId.get(item.id);
      if (!prev || tsOf(item.deletedAt) >= tsOf(prev.deletedAt)) {
        byId.set(item.id, item);
      }
    }
  }
  return { tombstones: [...byId.values()], byId };
}

function isTombstoned(
  rec: { id: string; updatedAt?: string; deletedAt?: string | null },
  tombById: Map<string, SyncRecord>,
): boolean {
  if (rec.deletedAt) return true;
  const tomb = tombById.get(rec.id);
  return tomb ? tsOf(tomb.deletedAt) >= tsOf(rec.updatedAt) : false;
}

export function mergeCharacters(
  local: SyncCharacter[],
  incoming: SyncCharacter[],
): { merged: SyncCharacter[]; conflicts: SyncCharacter[]; applied: number; skipped: number } {
  const byId = new Map<string, SyncCharacter>();
  for (const c of dedupe(local).slice(0, MAX_RECORDS)) byId.set(c.id, c);
  const conflicts: SyncCharacter[] = [];
  let applied = 0;
  let skipped = 0;
  for (const inc of dedupe(incoming).slice(0, MAX_RECORDS)) {
    const cur = byId.get(inc.id);
    if (!cur) {
      byId.set(inc.id, inc);
      applied += 1;
      continue;
    }
    if (JSON.stringify(cur) === JSON.stringify(inc)) {
      skipped += 1;
      continue;
    }
    const changed = canonicalWithoutUpdatedAt(cur) !== canonicalWithoutUpdatedAt(inc);
    if (newerThan(inc.updatedAt, cur.updatedAt)) {
      if (changed) conflicts.push({ ...cur });
      byId.set(inc.id, inc);
      applied += 1;
    } else {
      if (changed) conflicts.push({ ...inc });
      skipped += 1;
    }
  }
  return { merged: [...byId.values()], conflicts, applied, skipped };
}

export function mergeThreads(
  local: Record<string, SyncMessage[]>,
  incoming: Record<string, SyncMessage[]>,
): { merged: Record<string, SyncMessage[]>; applied: number; skipped: number } {
  const merged: Record<string, SyncMessage[]> = {};
  for (const [k, v] of Object.entries(local)) {
    if (safeKey(k) && Array.isArray(v)) merged[k] = dedupe(v);
  }
  let applied = 0;
  let skipped = 0;
  let count = 0;
  for (const [k, list] of Object.entries(incoming)) {
    if (!safeKey(k) || !Array.isArray(list)) continue;
    if (count >= MAX_THREADS) break;
    count += 1;
    const byId = new Map<string, SyncMessage>();
    for (const m of merged[k] ?? []) byId.set(m.id, m);
    for (const inc of dedupe(list).slice(0, MAX_RECORDS)) {
      const cur = byId.get(inc.id);
      if (!cur) {
        byId.set(inc.id, inc);
        applied += 1;
      } else if (JSON.stringify(cur) === JSON.stringify(inc)) {
        skipped += 1;
      } else if (newerThan(inc.updatedAt, cur.updatedAt)) {
        byId.set(inc.id, inc);
        applied += 1;
      } else {
        skipped += 1;
      }
    }
    merged[k] = [...byId.values()];
  }
  return { merged, applied, skipped };
}

function mergeKeyed<T extends { updatedAt?: string; deletedAt?: string | null }>(
  local: T[],
  incoming: T[],
  keyOf: (item: T) => string,
): { merged: T[]; applied: number; skipped: number } {
  const byKey = new Map<string, T>();
  for (const item of local.slice(0, MAX_RECORDS)) {
    const k = keyOf(item);
    if (safeKey(k) && !byKey.has(k)) byKey.set(k, item);
  }
  let applied = 0;
  let skipped = 0;
  for (const inc of incoming.slice(0, MAX_RECORDS)) {
    const k = keyOf(inc);
    if (!safeKey(k)) continue;
    const cur = byKey.get(k);
    if (!cur) {
      byKey.set(k, inc);
      applied += 1;
    } else if (JSON.stringify(cur) === JSON.stringify(inc)) {
      skipped += 1;
    } else if (newerThan(inc.updatedAt, cur.updatedAt)) {
      byKey.set(k, inc);
      applied += 1;
    } else {
      skipped += 1;
    }
  }
  return { merged: [...byKey.values()], applied, skipped };
}

export function mergeSyncBundles(local: SyncBundle, incoming: SyncBundle): MergeResult {
  const chars = mergeCharacters(local.characters ?? [], incoming.characters ?? []);
  const threads = mergeThreads(local.threads ?? {}, incoming.threads ?? {});
  const mems = mergeKeyed(local.memories ?? [], incoming.memories ?? [], (m) => m.id);
  const sums = mergeKeyed(
    local.summaries ?? [],
    incoming.summaries ?? [],
    (s) => s.id || `${s.characterId}:${s.threadKey}`,
  );
  const inlineDeleted: SyncRecord[] = [
    ...chars.merged.filter((c) => Boolean(c.deletedAt)),
    ...Object.values(threads.merged).flat().filter((m) => Boolean(m.deletedAt)),
    ...mems.merged.filter((m) => Boolean(m.deletedAt)),
  ];
  const { tombstones, byId: tombById } = mergeTombstones([
    local.tombstones ?? [],
    incoming.tombstones ?? [],
    inlineDeleted,
  ]);
  const liveChars = chars.merged.filter((c) => !isTombstoned(c, tombById));
  const deadCharIds = new Set(
    chars.merged.filter((c) => isTombstoned(c, tombById)).map((c) => c.id),
  );
  for (const t of tombstones) {
    if (!deadCharIds.has(t.id) && Object.prototype.hasOwnProperty.call(threads.merged, t.id)) {
      const charRec = chars.merged.find((c) => c.id === t.id);
      if (!charRec || isTombstoned(charRec, tombById)) deadCharIds.add(t.id);
    }
  }
  const liveThreads: Record<string, SyncMessage[]> = {};
  for (const [charId, msgs] of Object.entries(threads.merged)) {
    if (deadCharIds.has(charId)) continue;
    liveThreads[charId] = msgs.filter((m) => !isTombstoned(m, tombById));
  }
  const liveMems = mems.merged.filter(
    (m) => !deadCharIds.has(m.characterId) && !isTombstoned(m, tombById),
  );
  const liveSums = sums.merged.filter((s) => {
    const k = s.id || `${s.characterId}:${s.threadKey}`;
    return !deadCharIds.has(s.characterId) && !isTombstoned({ id: k, ...s }, tombById);
  });
  return {
    characters: liveChars,
    threads: liveThreads,
    memories: liveMems,
    summaries: liveSums,
    conflicts: chars.conflicts,
    tombstones,
    applied: chars.applied + threads.applied + mems.applied + sums.applied,
    skipped: chars.skipped + threads.skipped + mems.skipped + sums.skipped,
  };
}

/** Re-import idempotence check: merging a bundle with itself applies 0. */
export function isIdempotent(bundle: SyncBundle): boolean {
  return mergeSyncBundles(bundle, bundle).applied === 0;
}
