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

export const ALL_LOCAL_KEYS = [
  KEY_CHARS,
  KEY_THREADS,
  KEY_PROVIDER,
  KEY_CONSENT,
  KEY_ACTIVE_ID,
  KEY_MIGRATED,
  KEY_MEMORIES,
  KEY_SUMMARIES,
];
