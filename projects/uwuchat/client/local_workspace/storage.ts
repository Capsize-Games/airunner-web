import {
  DEFAULT_CONSENT,
  DEFAULT_MODELS,
  DEFAULT_PROVIDER,
  RETIRED_OPENROUTER_MODELS,
} from "./defaults";
import { migrateLocalCharacter } from "./sanitize";
import {
  ALL_LOCAL_KEYS,
  KEY_ACTIVE_ID,
  KEY_CHARS,
  KEY_CONSENT,
  KEY_MIGRATED,
  KEY_PROVIDER,
  KEY_SEARCH,
  KEY_SESSION_API_KEY,
  KEY_SYNC_OPTIN,
  KEY_THEME,
  KEY_THREADS,
  collectAllUwUChatLocalKeys,
  readStorageJson,
  writeStorageJson,
} from "./storageKeys";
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
export {
  ALL_LOCAL_KEYS,
  KEY_ACTIVE_ID,
  KEY_CHARS,
  KEY_CONSENT,
  KEY_MIGRATED,
  KEY_PROVIDER,
  KEY_SEARCH,
  KEY_SESSION_API_KEY,
  KEY_SYNC_OPTIN,
  KEY_THEME,
  KEY_THREADS,
  readStorageJson,
  writeStorageJson,
};

export function hasStoredUwUChatData(): boolean {
  try {
    const keys = collectAllUwUChatLocalKeys();
    if (keys.some((k) => window.localStorage.getItem(k) !== null)) {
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

export function loadSearchEndpoint(): string {
  try {
    return window.localStorage.getItem(KEY_SEARCH) ?? "";
  } catch {
    return "";
  }
}

export function saveSearchEndpoint(endpoint: string): void {
  try {
    const trimmed = endpoint.trim();
    if (trimmed) window.localStorage.setItem(KEY_SEARCH, trimmed);
    else window.localStorage.removeItem(KEY_SEARCH);
  } catch {
    // Ignore storage exceptions.
  }
}

export function loadSyncOptIn(): boolean {
  try {
    return window.localStorage.getItem(KEY_SYNC_OPTIN) === "1";
  } catch {
    return false;
  }
}

export function saveSyncOptIn(enabled: boolean): void {
  try {
    if (enabled) window.localStorage.setItem(KEY_SYNC_OPTIN, "1");
    else window.localStorage.removeItem(KEY_SYNC_OPTIN);
  } catch {
    // Ignore storage exceptions.
  }
}

export function loadTheme(): string {
  try {
    return window.localStorage.getItem(KEY_THEME) ?? "dark";
  } catch {
    return "dark";
  }
}

export function saveTheme(theme: string): void {
  try {
    window.localStorage.setItem(KEY_THEME, theme);
  } catch {
    // Ignore storage exceptions.
  }
}
