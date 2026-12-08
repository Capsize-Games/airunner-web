import {
  DEFAULT_CONSENT,
  DEFAULT_MODELS,
  DEFAULT_PROVIDER,
  RETIRED_OPENROUTER_MODELS,
} from "./defaults";
import type {
  LocalCharacter,
  LocalConsent,
  LocalProviderConfig,
} from "./types";

export {
  buildInitialThreads,
  migrateLocalCharacter,
  normalizeImportedWorkspace,
} from "./sanitize";
import { migrateLocalCharacter } from "./sanitize";
import {
  ALL_LOCAL_KEYS,
  KEY_ACTIVE_ID,
  KEY_CHARS,
  KEY_CONSENT,
  KEY_MIGRATED,
  KEY_PROVIDER,
  KEY_SESSION_API_KEY,
  KEY_THREADS,
  readStorageJson,
  writeStorageJson,
} from "./storageKeys";

export {
  ALL_LOCAL_KEYS,
  KEY_ACTIVE_ID,
  KEY_CHARS,
  KEY_CONSENT,
  KEY_MIGRATED,
  KEY_PROVIDER,
  KEY_SESSION_API_KEY,
  KEY_THREADS,
  readStorageJson,
  writeStorageJson,
};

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

/** Fill empty v2 defaults for characters stored before CharacterCard v2. */
export function loadStoredCharacters(): LocalCharacter[] {
  return readStorageJson<LocalCharacter[]>(KEY_CHARS, []).map(
    migrateLocalCharacter,
  );
}

export function loadStoredConsent(): LocalConsent {
  return readStorageJson<LocalConsent>(KEY_CONSENT, DEFAULT_CONSENT);
}
