/**
 * IndexedDB-backed workspace documents for `/chat`.
 *
 * Migration, atomic load/save, usage estimates, and 1-click wipe live here.
 * Export/quota helpers live in `workspaceExport.ts` and scalar settings in
 * `storage.ts`.
 */

import { deleteAvatarDatabase, revokeAllAvatarUrls } from "./avatarStore";
import { STARTER_CHARACTERS } from "./defaults";
import {
  STORE_CHARACTERS,
  STORE_MESSAGES,
  STORE_THREADS,
  deleteLocalDatabase,
  estimateLocalBytes,
  getAllRecords,
  getRecord,
  localDbExists,
  putRecord,
  saveWorkspaceAtomic,
  type ThreadMeta,
} from "./idb";
import { notifyLocalTabs } from "./localSync";
import {
  clearMemoryMirror,
  hydrateMemoryFromIDB,
  replaceAllFacts,
  replaceAllSummaries,
} from "./memory";
import { clearDraftMirror, hydrateDraftsFromIDB } from "./persona";
import {
  buildInitialThreads,
  migrateLocalCharacter,
  normalizeImportedWorkspace,
} from "./sanitize";
import {
  hasStoredUwUChatData,
  loadSearchEndpoint,
  loadSyncOptIn,
  loadTheme,
  saveSearchEndpoint,
  saveSyncOptIn,
  saveTheme,
} from "./storage";
import {
  KEY_CHARS,
  KEY_MIGRATED,
  KEY_SESSION_API_KEY,
  KEY_THREADS,
  LOCAL_KEY_PREFIX,
  collectAllUwUChatLocalKeys,
  readStorageJson,
  writeStorageJson,
} from "./storageKeys";
import type { LocalCharacter, LocalMessage, StoredMessage } from "./types";

export {
  loadSearchEndpoint,
  loadSyncOptIn,
  loadTheme,
  saveSearchEndpoint,
  saveSyncOptIn,
  saveTheme,
};
export {
  estimateAttachmentsBytes,
  estimateQuota,
  exportBrowserWorkspaceJson,
} from "./workspaceExport";

function fromStored(stored: StoredMessage): LocalMessage {
  const { characterId: _omit, ...msg } = stored;
  return msg;
}

export async function migrateLegacyToIDB(): Promise<boolean> {
  if (readStorageJson<string | null>(KEY_MIGRATED, null) === "done") {
    await hydrateMemoryFromIDB();
    await hydrateDraftsFromIDB();
    return false;
  }
  const legacyChars = readStorageJson<unknown[]>(KEY_CHARS, []);
  const legacyThreads = readStorageJson<Record<string, unknown>>(
    KEY_THREADS,
    {},
  );
  if (!legacyChars.length && !Object.keys(legacyThreads).length) {
    await hydrateMemoryFromIDB();
    await hydrateDraftsFromIDB();
    writeStorageJson(KEY_MIGRATED, "done");
    return false;
  }
  const normalized = normalizeImportedWorkspace(
    JSON.stringify({ characters: legacyChars, threads: legacyThreads }),
  );
  await saveWorkspaceToIDB(normalized.characters, normalized.threads, {});
  await replaceAllFacts(normalized.memories);
  await replaceAllSummaries(normalized.summaries);
  await hydrateMemoryFromIDB();
  await hydrateDraftsFromIDB();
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
  const characters = (chars.length > 0 ? chars : STARTER_CHARACTERS).map(
    migrateLocalCharacter,
  );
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
  await saveWorkspaceAtomic(characters, threads, branches);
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
  clearMemoryMirror();
  clearDraftMirror();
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
    for (const key of collectAllUwUChatLocalKeys()) {
      window.localStorage.removeItem(key);
    }
    window.sessionStorage.removeItem(KEY_SESSION_API_KEY);
    for (let i = window.sessionStorage.length - 1; i >= 0; i -= 1) {
      const k = window.sessionStorage.key(i);
      if (k && k.startsWith(LOCAL_KEY_PREFIX)) {
        window.sessionStorage.removeItem(k);
      }
    }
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
    for (const key of collectAllUwUChatLocalKeys()) {
      const val = window.localStorage.getItem(key);
      if (val) localBytes += val.length * 2;
    }
  } catch {
    return { bytes: 0, characterCount: 0, messageCount: 0 };
  }
  const dbPresent = await localDbExists();
  if (dbPresent === false || (dbPresent === null && !hasStoredUwUChatData())) {
    return { bytes: localBytes, characterCount: 0, messageCount: 0 };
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
