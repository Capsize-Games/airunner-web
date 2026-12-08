import {
  isReadableBackupVersion,
  portableToChat,
  type PortableBundleLike,
} from "../local_workspace/characterAdapter";
import { loadAllFacts, loadAllSummaries } from "../local_workspace/memory";
import { normalizeImportedWorkspace } from "../local_workspace/sanitize";
import type {
  MergeResult,
  SyncBundle,
  SyncCharacter,
  SyncMessage,
  SyncRecord,
} from "../local_workspace/sync";
import { decryptBundle } from "../local_workspace/syncCrypto";
import type { PairedDevice } from "../local_workspace/pairing";
import type { LocalCharacter, LocalMessage } from "../local_workspace/types";

export interface SyncMetaStore {
  lastSyncedAt: string;
  tombstones: SyncRecord[];
}

export interface PairingStore {
  nodeOrigin: string;
  devices: PairedDevice[];
  tokens: Record<string, string>;
}

export function countPendingSince(
  enabled: boolean,
  lastSyncedAt: string,
  characters: LocalCharacter[],
  threads: Record<string, LocalMessage[]>,
): number {
  if (!enabled) return 0;
  const since = lastSyncedAt ? Date.parse(lastSyncedAt) : 0;
  let count = 0;
  for (const c of characters) {
    if (!since || Date.parse(c.updatedAt ?? c.createdAt) > since) count += 1;
  }
  for (const list of Object.values(threads)) {
    for (const m of list) {
      if (!since || Date.parse(m.updatedAt ?? m.createdAt) > since) count += 1;
    }
  }
  return count;
}

export function findActiveToken(pairing: PairingStore): string {
  for (let i = pairing.devices.length - 1; i >= 0; i -= 1) {
    const d = pairing.devices[i];
    if (!d.revoked && pairing.tokens[d.id]) return pairing.tokens[d.id];
  }
  return "";
}

export interface SyncConflictItem {
  id: string;
  mine: SyncCharacter;
  theirs: SyncCharacter;
  winner: "mine" | "theirs";
}

export async function buildSyncBundle(params: {
  characters: LocalCharacter[];
  threads: Record<string, LocalMessage[]>;
  tombstones: SyncRecord[];
}): Promise<SyncBundle> {
  const [memories, summaries] = await Promise.all([
    loadAllFacts(),
    loadAllSummaries(),
  ]);
  const syncThreads: Record<string, SyncMessage[]> = {};
  for (const [k, list] of Object.entries(params.threads)) {
    syncThreads[k] = list.map((m) => ({ ...m }));
  }
  return {
    format: "uwuchat-local-sync-v2",
    schemaVersion: 2,
    exportedAt: new Date().toISOString(),
    revision: `rev-${Date.now().toString(36)}`,
    characters: params.characters.map((c) => ({ ...c })),
    threads: syncThreads,
    memories: memories.map((m) => ({ ...m })),
    summaries: summaries.map((s) => ({ ...s })),
    tombstones: params.tombstones,
  };
}

function isEncryptedEnvelope(raw: string): boolean {
  try {
    const obj = JSON.parse(raw) as Record<string, unknown>;
    if (!obj || typeof obj !== "object") return false;
    if (typeof obj.headerB64 === "string" && typeof obj.data === "string") {
      return true;
    }
    const hdr = obj.header as Record<string, unknown> | undefined;
    return Boolean(hdr && hdr.magic === "UWCHAT1");
  } catch {
    return false;
  }
}

export async function decodeSyncPayload(
  raw: string,
  passphrase: string,
): Promise<SyncBundle> {
  const plain = isEncryptedEnvelope(raw)
    ? await decryptBundle(raw, passphrase)
    : raw;
  const parsed = JSON.parse(plain) as Record<string, unknown>;
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    throw new Error("Invalid sync backup format.");
  }
  if (parsed.format === "uwuchat.character") {
    const ch = portableToChat(parsed as unknown as PortableBundleLike);
    return {
      format: "uwuchat-local-sync-v2",
      schemaVersion: 2,
      exportedAt: new Date().toISOString(),
      revision: "single-char",
      characters: [ch],
      threads: {},
    };
  }
  if (
    parsed.schemaVersion !== undefined &&
    !isReadableBackupVersion(parsed.schemaVersion)
  ) {
    throw new Error("Unsupported backup schema version.");
  }
  if (parsed.format === "uwuchat-local-sync-v2") {
    return parsed as unknown as SyncBundle;
  }
  const norm = normalizeImportedWorkspace(plain);
  return {
    format: "uwuchat-local-sync-v2",
    schemaVersion: 2,
    exportedAt: String(parsed.exportedAt ?? new Date().toISOString()),
    revision: "v1-import",
    characters: norm.characters,
    threads: norm.threads,
    memories: norm.memories,
    summaries: norm.summaries,
  };
}

export function buildConflictItems(
  local: SyncBundle,
  incoming: SyncBundle,
  merged: MergeResult,
): SyncConflictItem[] {
  const localMap = new Map(local.characters.map((c) => [c.id, c]));
  const incMap = new Map(incoming.characters.map((c) => [c.id, c]));
  const mergedMap = new Map(merged.characters.map((c) => [c.id, c]));
  const out: SyncConflictItem[] = [];
  for (const loser of merged.conflicts) {
    const mine = localMap.get(loser.id);
    const theirs = incMap.get(loser.id);
    const win = mergedMap.get(loser.id);
    if (!mine || !theirs || !win) continue;
    const winner =
      JSON.stringify(win) === JSON.stringify(theirs) ? "theirs" : "mine";
    out.push({ id: loser.id, mine, theirs, winner });
  }
  return out;
}

export function toLocalCharacter(
  sc: SyncCharacter,
  base?: LocalCharacter,
): LocalCharacter {
  return {
    id: sc.id,
    name: sc.name,
    tagline: sc.tagline ?? base?.tagline ?? "",
    systemPrompt: sc.systemPrompt ?? base?.systemPrompt ?? "",
    greeting: sc.greeting ?? base?.greeting ?? "",
    accent: sc.accent ?? base?.accent ?? "#38bdf8",
    temperature: sc.temperature ?? base?.temperature ?? 0.7,
    createdAt: sc.createdAt ?? base?.createdAt ?? new Date().toISOString(),
    isStarter: sc.isStarter ?? base?.isStarter,
    avatarBlobId: sc.avatarBlobId ?? base?.avatarBlobId,
    voiceId: sc.voiceId ?? base?.voiceId,
    exampleDialogues: sc.exampleDialogues ?? base?.exampleDialogues,
    lore: sc.lore ?? base?.lore,
    toolPermissions:
      (sc.toolPermissions as LocalCharacter["toolPermissions"]) ??
      base?.toolPermissions,
    updatedAt: new Date().toISOString(),
  };
}
