import { deleteAvatarDatabase, revokeAllAvatarUrls } from "./avatarStore";
import {
  DEFAULT_CONSENT,
  DEFAULT_MODELS,
  DEFAULT_PROVIDER,
  RETIRED_OPENROUTER_MODELS,
  STARTER_CHARACTERS,
} from "./defaults";
import { KEY_MEMORIES, KEY_SUMMARIES } from "./memory";
import {
  buildInitialThreads,
  migrateLocalCharacter,
  normalizeImportedWorkspace,
} from "./sanitize";
import type {
  LocalCharacter,
  LocalConsent,
  LocalMessage,
  LocalProviderConfig,
  LocalWorkspaceBackup,
  MemoryFact,
  ThreadSummary,
} from "./types";

export {
  buildInitialThreads,
  migrateLocalCharacter,
  normalizeImportedWorkspace,
};

export const KEY_CHARS = "uwuchat_local_v1_characters";
export const KEY_THREADS = "uwuchat_local_v1_threads";
export const KEY_PROVIDER = "uwuchat_local_v1_provider";
export const KEY_SESSION_API_KEY = "uwuchat_local_v1_session_api_key";
export const KEY_CONSENT = "uwuchat_local_v1_consent";
export const KEY_ACTIVE_ID = "uwuchat_local_v1_active_char";

const ALL_LOCAL_KEYS = [
  KEY_CHARS,
  KEY_THREADS,
  KEY_PROVIDER,
  KEY_CONSENT,
  KEY_ACTIVE_ID,
  KEY_MEMORIES,
  KEY_SUMMARIES,
];

export function hasStoredUwUChatData(): boolean {
  try {
    if (ALL_LOCAL_KEYS.some((k) => window.localStorage.getItem(k) !== null)) {
      return true;
    }
    return window.sessionStorage.getItem(KEY_SESSION_API_KEY) !== null;
  } catch {
    return false;
  }
}

export function readStorageJson<T>(key: string, fallback: T): T {
  try {
    const raw = window.localStorage.getItem(key);
    if (!raw) return fallback;
    return JSON.parse(raw) as T;
  } catch {
    return fallback;
  }
}

export function writeStorageJson(key: string, value: unknown): void {
  try {
    window.localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Ignore quota/private-mode storage exceptions gracefully.
  }
}

export function loadStoredProvider(): LocalProviderConfig {
  const stored = readStorageJson<Partial<LocalProviderConfig>>(
    KEY_PROVIDER,
    {},
  );
  const merged: LocalProviderConfig = { ...DEFAULT_PROVIDER, ...stored };
  if (
    merged.kind === "openrouter" &&
    RETIRED_OPENROUTER_MODELS.has(merged.model.trim())
  ) {
    merged.model = DEFAULT_MODELS.openrouter;
  }
  if (merged.sessionOnlyKey) {
    try {
      merged.apiKey = window.sessionStorage.getItem(KEY_SESSION_API_KEY) ?? "";
    } catch {
      merged.apiKey = "";
    }
  }
  return merged;
}

export function persistStoredProvider(next: LocalProviderConfig): void {
  if (next.sessionOnlyKey) {
    writeStorageJson(KEY_PROVIDER, { ...next, apiKey: "" });
    try {
      window.sessionStorage.setItem(KEY_SESSION_API_KEY, next.apiKey);
    } catch {
      // Ignore sessionStorage exceptions.
    }
  } else {
    writeStorageJson(KEY_PROVIDER, next);
    try {
      window.sessionStorage.removeItem(KEY_SESSION_API_KEY);
    } catch {
      // Ignore sessionStorage exceptions.
    }
  }
}

export function loadStoredCharacters(): LocalCharacter[] {
  return readStorageJson<LocalCharacter[]>(KEY_CHARS, []).map(
    migrateLocalCharacter,
  );
}

export function clearAllBrowserUwUChatData(): void {
  try {
    for (const key of ALL_LOCAL_KEYS) {
      window.localStorage.removeItem(key);
    }
    window.sessionStorage.removeItem(KEY_SESSION_API_KEY);
  } catch {
    // Ignore storage unavailability.
  }
  // Avatar Blobs live in IndexedDB; deletion runs detached so this stays sync.
  revokeAllAvatarUrls();
  void deleteAvatarDatabase().catch(() => {});
}

/** Awaitable wipe used where callers can wait for avatar Blob removal. */
export async function clearAllBrowserUwUChatDataAsync(): Promise<void> {
  clearAllBrowserUwUChatData();
  try {
    await deleteAvatarDatabase();
  } catch {
    // Ignore IDB unavailability.
  }
}

export function estimateBrowserUwUChatBytes(): {
  bytes: number;
  characterCount: number;
  messageCount: number;
} {
  let bytes = 0;
  try {
    for (const key of ALL_LOCAL_KEYS) {
      const val = window.localStorage.getItem(key);
      if (val) bytes += val.length * 2;
    }
  } catch {
    return { bytes: 0, characterCount: 0, messageCount: 0 };
  }
  const chars = readStorageJson<LocalCharacter[]>(KEY_CHARS, []);
  const threads = readStorageJson<Record<string, LocalMessage[]>>(
    KEY_THREADS,
    {},
  );
  const messageCount = Object.values(threads).reduce(
    (sum, list) => sum + (Array.isArray(list) ? list.length : 0),
    0,
  );
  return { bytes, characterCount: chars.length, messageCount };
}

export function exportBrowserWorkspaceJson(includeApiKey = false): string {
  const characters = readStorageJson<LocalCharacter[]>(
    KEY_CHARS,
    STARTER_CHARACTERS,
  );
  const threads = readStorageJson<Record<string, LocalMessage[]>>(
    KEY_THREADS,
    {},
  );
  const memories = readStorageJson<MemoryFact[]>(KEY_MEMORIES, []);
  const summaries = readStorageJson<ThreadSummary[]>(KEY_SUMMARIES, []);
  const provider = loadStoredProvider();
  const payload: LocalWorkspaceBackup = {
    schemaVersion: 1,
    exportedAt: new Date().toISOString(),
    characters,
    threads,
    memories,
    summaries,
    provider: includeApiKey ? provider : { ...provider, apiKey: undefined },
  };
  return JSON.stringify(payload, null, 2);
}

export function loadStoredConsent(): LocalConsent {
  return readStorageJson<LocalConsent>(KEY_CONSENT, DEFAULT_CONSENT);
}
