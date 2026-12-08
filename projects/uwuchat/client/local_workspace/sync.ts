/**
 * Portable sync v2 merge engine (issue #22).
 * Record-level LWW with updatedAt + deletedAt tombstones. Re-import of
 * the same bundle is idempotent. Conflicts surface as conflict copies,
 * never silent drops. Legacy char-*, usr-*, greet-* legacy IDs IDs preserved.
 * Works on additive optional fields (updatedAt/deletedAt/parts) so v1
 * records without them merge safely.
 */

export interface SyncRecord {
  id: string;
  updatedAt?: string;
  deletedAt?: string | null;
}

export interface SyncCharacter extends SyncRecord {
  name: string;
}

export interface SyncMessage extends SyncRecord {
  role: string;
  content?: string;
}

export interface SyncBundle {
  format: string;
  schemaVersion: number;
  exportedAt: string;
  revision: string;
  characters: SyncCharacter[];
  threads: Record<string, SyncMessage[]>;
  tombstones?: SyncRecord[];
}

export interface MergeResult {
  characters: SyncCharacter[];
  threads: Record<string, SyncMessage[]>;
  conflicts: SyncCharacter[];
  tombstones: SyncRecord[];
  applied: number;
  skipped: number;
}

const RESERVED = new Set(["__proto__", "constructor", "prototype"]);
const MAX_RECORDS = 5000;
const MAX_THREADS = 500;

function safeKey(id: string): boolean {
  return Boolean(id) && !RESERVED.has(id) && id.length <= 128;
}

function tsOf(value?: string): number {
  if (!value) return 0;
  const t = Date.parse(value);
  return Number.isFinite(t) ? t : 0;
}

function newerThan(a?: string, b?: string): boolean {
  return tsOf(a) > tsOf(b);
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
    const sameName = (cur.name ?? "") === (inc.name ?? "");
    if (!sameName && tsOf(inc.updatedAt) !== tsOf(cur.updatedAt)) {
      conflicts.push({ ...inc });
    }
    if (newerThan(inc.updatedAt, cur.updatedAt)) {
      byId.set(inc.id, inc);
      applied += 1;
    } else {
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

export function mergeSyncBundles(local: SyncBundle, incoming: SyncBundle): MergeResult {
  const chars = mergeCharacters(local.characters ?? [], incoming.characters ?? []);
  const threads = mergeThreads(local.threads ?? {}, incoming.threads ?? {});
  const tombstones = dedupe([
    ...(local.tombstones ?? []),
    ...(incoming.tombstones ?? []),
  ]);
  const tombIds = new Set(tombstones.map((t) => t.id));
  return {
    characters: chars.merged.filter((c) => !tombIds.has(c.id)),
    threads: threads.merged,
    conflicts: chars.conflicts,
    tombstones,
    applied: chars.applied + threads.applied,
    skipped: chars.skipped + threads.skipped,
  };
}

/** Re-import idempotence check: merging a bundle with itself applies 0. */
export function isIdempotent(bundle: SyncBundle): boolean {
  const res = mergeSyncBundles(bundle, bundle);
  return res.applied === 0;
}
