/**
 * IndexedDB-backed workspace documents for `/chat`.
 *
 * Migration, load/save, usage estimates, v2 export, and 1-click wipe live
 * here. Small scalar settings (active id, consent, provider) stay in
 * `storage.ts` (localStorage/sessionStorage).
 */

import {
  deleteAvatarDatabase,
  revokeAllAvatarUrls,
} from "./avatarStore";
import { STARTER_CHARACTERS } from "./defaults";
import {
  STORE_CHARACTERS,
  STORE_MESSAGES,
  STORE_THREADS,
  deleteLocalDatabase,
  deleteRecord,
  estimateLocalBytes,
  getAllRecords,
  getRecord,
  putRecord,
} from "./idb";
import type { ThreadMeta } from "./idb";
import { notifyLocalTabs } from "./localSync";
import { readAllFacts, readAllSummaries } from "./memory";
import { buildInitialThreads, normalizeImportedWorkspace } from "./sanitize";
import { loadStoredProvider } from "./storage";
import {
  ALL_LOCAL_KEYS,
  KEY_CHARS,
  KEY_MEMORIES,
  KEY_MIGRATED,
  KEY_SESSION_API_KEY,
  KEY_SUMMARIES,
  KEY_THREADS,
  readStorageJson,
  writeStorageJson,
} from "./storageKeys";
import type {
  LocalCharacter,
  LocalMessage,
  LocalWorkspaceBackup,
  StoredMessage,
} from "./types";

function toStored(charId: string, msg: LocalMessage): StoredMessage {
  return { ...msg, characterId: charId };
}

function fromStored(stored: StoredMessage): LocalMessage {
  const { characterId: _omit, ...msg } = stored;
  return msg;
}

export async function migrateLegacyToIDB(): Promise<boolean> {
  if (readStorageJson<string | null>(KEY_MIGRATED, null) === "done") {
    return false;
  }
  const legacyChars = readStorageJson<unknown[]>(KEY_CHARS, []);
  const legacyThreads = readStorageJson<Record<string, unknown>>(
    KEY_THREADS,
    {},
  );
  if (!legacyChars.length && !Object.keys(legacyThreads).length) {
    writeStorageJson(KEY_MIGRATED, "done");
    return false;
  }
  const normalized = normalizeImportedWorkspace(
    JSON.stringify({ characters: legacyChars, threads: legacyThreads }),
  );
  await saveWorkspaceToIDB(normalized.characters, normalized.threads, {});
  writeStorageJson(KEY_MEMORIES, normalized.memories);
  writeStorageJson(KEY_SUMMARIES, normalized.summaries);
  try {
    window.localStorage.removeItem(KEY_CHARS);
    window.localStorage.removeItem(KEY_THREADS);
  } catch {
    // Ignore storage unavailability; IDB already holds the data.
  }
  writeStorageJson(KEY_MIGRATED, "done");
  return true;
}

export async function loadWorkspaceFromIDB(): Promise<{
  characters: LocalCharacter[];
  threads: Record<string, LocalMessage[]>;
  branches: Record<string, string | null>;
}> {
  const [chars, stored, metas] = await Promise.all([
    getAllRecords<LocalCharacter>(STORE_CHARACTERS),
    getAllRecords<StoredMessage>(STORE_MESSAGES),
    getAllRecords<ThreadMeta>(STORE_THREADS),
  ]);
  const characters = chars.length > 0 ? chars : STARTER_CHARACTERS;
  const threads: Record<string, LocalMessage[]> = {};
  for (const m of stored) {
    if (!threads[m.characterId]) threads[m.characterId] = [];
    threads[m.characterId].push(fromStored(m));
  }
  for (const list of Object.values(threads)) {
    list.sort((a, b) => a.createdAt.localeCompare(b.createdAt));
  }
  const branches: Record<string, string | null> = {};
  for (const meta of metas) branches[meta.characterId] = meta.activeBranchId;
  return {
    characters,
    threads: buildInitialThreads(characters, threads),
    branches,
  };
}

export async function saveWorkspaceToIDB(
  characters: LocalCharacter[],
  threads: Record<string, LocalMessage[]>,
  branches: Record<string, string | null>,
): Promise<void> {
  for (const c of characters) {
    await putRecord(STORE_CHARACTERS, c);
  }
  const seen = new Set<string>();
  for (const [charId, list] of Object.entries(threads)) {
    for (const m of list) {
      seen.add(m.id);
      await putRecord(STORE_MESSAGES, toStored(charId, m));
    }
  }
  const previous = await getAllRecords<StoredMessage>(STORE_MESSAGES);
  for (const m of previous) {
    if (!seen.has(m.id)) await deleteRecord(STORE_MESSAGES, m.id);
  }
  for (const [charId, activeBranchId] of Object.entries(branches)) {
    const meta: ThreadMeta = {
      characterId: charId,
      activeBranchId,
      updatedAt: new Date().toISOString(),
    };
    await putRecord(STORE_THREADS, meta);
  }
  notifyLocalTabs("uwuchat-write");
}

export async function saveThreadMeta(
  characterId: string,
  activeBranchId: string | null,
): Promise<void> {
  const meta: ThreadMeta = {
    characterId,
    activeBranchId,
    updatedAt: new Date().toISOString(),
  };
  await putRecord(STORE_THREADS, meta);
}

export async function readThreadMeta(
  characterId: string,
): Promise<string | null | undefined> {
  const meta = await getRecord<ThreadMeta>(STORE_THREADS, characterId);
  return meta?.activeBranchId;
}

export async function clearAllBrowserUwUChatData(): Promise<void> {
  try {
    await deleteLocalDatabase();
  } catch {
    // Fall through to key removal; IDB may be unavailable in this context.
  }
  revokeAllAvatarUrls();
  try {
    await deleteAvatarDatabase();
  } catch {
    // Avatar store may be unavailable; keys are still removed below.
  }
  try {
    for (const key of ALL_LOCAL_KEYS) {
      window.localStorage.removeItem(key);
    }
    window.sessionStorage.removeItem(KEY_SESSION_API_KEY);
  } catch {
    // Ignore storage unavailability.
  }
  notifyLocalTabs("uwuchat-wipe");
}

export async function estimateBrowserUwUChatBytes(): Promise<{
  bytes: number;
  characterCount: number;
  messageCount: number;
}> {
  let localBytes = 0;
  try {
    for (const key of ALL_LOCAL_KEYS) {
      const val = window.localStorage.getItem(key);
      if (val) localBytes += val.length * 2;
    }
  } catch {
    return { bytes: 0, characterCount: 0, messageCount: 0 };
  }
  try {
    const idb = await estimateLocalBytes();
    return {
      bytes: idb.bytes + localBytes,
      characterCount: idb.characterCount,
      messageCount: idb.messageCount,
    };
  } catch {
    const chars = readStorageJson<LocalCharacter[]>(KEY_CHARS, []);
    return {
      bytes: localBytes,
      characterCount: chars.length,
      messageCount: 0,
    };
  }
}

export async function exportBrowserWorkspaceJson(
  includeApiKey = false,
): Promise<string> {
  let characters = STARTER_CHARACTERS;
  let threads: Record<string, LocalMessage[]> = {};
  try {
    const loaded = await loadWorkspaceFromIDB();
    characters = loaded.characters;
    threads = loaded.threads;
  } catch {
    // Fall back to starters when IndexedDB is unavailable.
  }
  const provider = loadStoredProvider();
  const payload: LocalWorkspaceBackup = {
    schemaVersion: 2,
    exportedAt: new Date().toISOString(),
    characters,
    threads,
    memories: readAllFacts(),
    summaries: readAllSummaries(),
    provider: includeApiKey ? provider : { ...provider, apiKey: undefined },
  };
  return JSON.stringify(payload, null, 2);
}

export async function estimateQuota(): Promise<{
  quota?: number;
  usage?: number;
} | null> {
  try {
    const estimate = await navigator.storage?.estimate?.();
    if (!estimate) return null;
    return { quota: estimate.quota, usage: estimate.usage };
  } catch {
    return null;
  }
}
