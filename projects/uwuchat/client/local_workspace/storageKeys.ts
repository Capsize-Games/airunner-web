/** Shared localStorage key constants for `/chat` browser-local storage. */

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

export const KEY_CHARS = "uwuchat_local_v1_characters";
export const KEY_THREADS = "uwuchat_local_v1_threads";
export const KEY_PROVIDER = "uwuchat_local_v1_provider";
export const KEY_SESSION_API_KEY = "uwuchat_local_v1_session_api_key";
export const KEY_CONSENT = "uwuchat_local_v1_consent";
export const KEY_ACTIVE_ID = "uwuchat_local_v1_active_char";
export const KEY_MIGRATED = "uwuchat_local_v1_migrated_to_idb";
export const KEY_MEMORIES = "uwuchat_local_v1_memories";
export const KEY_SUMMARIES = "uwuchat_local_v1_summaries";
export const KEY_PERSONA = "uwuchat_local_v1_persona";
export const KEY_SEARCH = "uwuchat_local_v1_search";
export const KEY_SYNC_OPTIN = "uwuchat_local_v1_sync_optin";
export const KEY_THEME = "uwuchat_local_theme";
export const KEY_SUMMARIZER_BACKOFF = "uwuchat_local_v1_summarizer_backoff";
export const KEY_SIGNAL = "uwuchat_local_v1_signal";

export const PREFIX_DRAFT = "uwuchat_local_v1_draft_";
export const PREFIX_SYNC = "uwuchat_local_v1_sync_";
export const LOCAL_KEY_PREFIX = "uwuchat_local";

export const ALL_LOCAL_KEYS = [
  KEY_CHARS,
  KEY_THREADS,
  KEY_PROVIDER,
  KEY_CONSENT,
  KEY_ACTIVE_ID,
  KEY_MIGRATED,
  KEY_MEMORIES,
  KEY_SUMMARIES,
  KEY_PERSONA,
  KEY_SEARCH,
  KEY_SYNC_OPTIN,
  KEY_THEME,
  KEY_SUMMARIZER_BACKOFF,
  KEY_SIGNAL,
];

export const LOCAL_KEY_PREFIXES = [PREFIX_DRAFT, PREFIX_SYNC];

/** Collect every `uwuchat_local*` key currently in localStorage. */
export function collectAllUwUChatLocalKeys(): string[] {
  const keys = new Set<string>(ALL_LOCAL_KEYS);
  try {
    for (let i = 0; i < window.localStorage.length; i += 1) {
      const k = window.localStorage.key(i);
      if (!k) continue;
      if (
        k.startsWith(LOCAL_KEY_PREFIX) ||
        LOCAL_KEY_PREFIXES.some((prefix) => k.startsWith(prefix))
      ) {
        keys.add(k);
      }
    }
  } catch {
    // Ignore storage access failures.
  }
  return [...keys];
}
