import {
  deleteDraftRecord,
  listDraftRecords,
  localDbExists,
  putDraftRecord,
} from "./idb";
import { KEY_PERSONA, PREFIX_DRAFT } from "./storageKeys";
import type { UserPersona } from "./types";

export const DEFAULT_PERSONA: UserPersona = {
  displayName: "",
  pronouns: "",
  note: "",
};

const MAX_DRAFT_CHARS = 8000;
const draftsCache = new Map<string, string>();

export function loadPersona(): UserPersona {
  try {
    const raw = window.localStorage.getItem(KEY_PERSONA);
    if (!raw) return { ...DEFAULT_PERSONA };
    const json = JSON.parse(raw) as Partial<UserPersona>;
    return {
      displayName: String(json.displayName ?? "").slice(0, 80),
      pronouns: String(json.pronouns ?? "").slice(0, 40),
      note: String(json.note ?? "").slice(0, 500),
    };
  } catch {
    return { ...DEFAULT_PERSONA };
  }
}

export function savePersona(next: UserPersona): void {
  try {
    window.localStorage.setItem(
      KEY_PERSONA,
      JSON.stringify({
        displayName: next.displayName.slice(0, 80),
        pronouns: next.pronouns.slice(0, 40),
        note: next.note.slice(0, 500),
      }),
    );
  } catch {
    // Ignore quota/private-mode failures.
  }
}

export function personaPromptBlock(persona: UserPersona): string {
  const bits: string[] = [];
  if (persona.displayName.trim()) {
    bits.push(`The user's preferred name is ${persona.displayName.trim()}.`);
  }
  if (persona.pronouns.trim()) {
    bits.push(`Use pronouns ${persona.pronouns.trim()} for the user.`);
  }
  if (persona.note.trim()) {
    bits.push(`User note: ${persona.note.trim()}`);
  }
  return bits.join(" ");
}

export function draftKey(characterId: string): string {
  return `${PREFIX_DRAFT}${characterId}`;
}

function collectLegacyDraftKeys(): Array<{ key: string; characterId: string }> {
  const found: Array<{ key: string; characterId: string }> = [];
  try {
    for (let i = 0; i < window.localStorage.length; i += 1) {
      const k = window.localStorage.key(i);
      if (k && k.startsWith(PREFIX_DRAFT)) {
        found.push({ key: k, characterId: k.slice(PREFIX_DRAFT.length) });
      }
    }
  } catch {
    // Ignore storage unavailability.
  }
  return found;
}

export function clearDraftMirror(): void {
  draftsCache.clear();
}

/** Migrate legacy `uwuchat_local_v1_draft_*` keys into IDB `drafts` store. */
export async function hydrateDraftsFromIDB(): Promise<void> {
  if (typeof indexedDB === "undefined") return;
  const legacy = collectLegacyDraftKeys();
  const exists = await localDbExists();
  if (exists === false && legacy.length === 0) {
    draftsCache.clear();
    return;
  }
  const rows = await listDraftRecords();
  for (const row of rows) {
    if (row.text) draftsCache.set(row.characterId, row.text);
  }
  for (const item of legacy) {
    try {
      const val = window.localStorage.getItem(item.key) ?? "";
      if (val && !draftsCache.has(item.characterId)) {
        const clamped = val.slice(0, MAX_DRAFT_CHARS);
        draftsCache.set(item.characterId, clamped);
        await putDraftRecord(item.characterId, clamped);
      }
      window.localStorage.removeItem(item.key);
    } catch {
      // Ignore storage exceptions.
    }
  }
}

export function loadDraft(characterId: string): string {
  if (draftsCache.has(characterId)) {
    return draftsCache.get(characterId) ?? "";
  }
  try {
    const legacy = window.localStorage.getItem(draftKey(characterId));
    if (legacy) {
      const clamped = legacy.slice(0, MAX_DRAFT_CHARS);
      draftsCache.set(characterId, clamped);
      if (typeof indexedDB !== "undefined") {
        void putDraftRecord(characterId, clamped)
          .then(() => {
            try {
              window.localStorage.removeItem(draftKey(characterId));
            } catch {
              // Ignore cleanup failures.
            }
          })
          .catch(() => {});
      }
      return clamped;
    }
  } catch {
    // Ignore storage failures.
  }
  return "";
}

export async function loadDraftAsync(characterId: string): Promise<string> {
  await hydrateDraftsFromIDB();
  return loadDraft(characterId);
}

export function saveDraft(characterId: string, text: string): void {
  const clamped = text ? text.slice(0, MAX_DRAFT_CHARS) : "";
  if (!clamped) draftsCache.delete(characterId);
  else draftsCache.set(characterId, clamped);
  try {
    window.localStorage.removeItem(draftKey(characterId));
  } catch {
    // Ignore cleanup failures.
  }
  if (typeof indexedDB !== "undefined") {
    const op = clamped
      ? putDraftRecord(characterId, clamped)
      : deleteDraftRecord(characterId);
    void op.catch(() => {});
  }
}

export async function saveDraftAsync(
  characterId: string,
  text: string,
): Promise<void> {
  const clamped = text ? text.slice(0, MAX_DRAFT_CHARS) : "";
  if (!clamped) draftsCache.delete(characterId);
  else draftsCache.set(characterId, clamped);
  try {
    window.localStorage.removeItem(draftKey(characterId));
  } catch {
    // Ignore cleanup failures.
  }
  if (typeof indexedDB !== "undefined") {
    if (clamped) await putDraftRecord(characterId, clamped);
    else await deleteDraftRecord(characterId);
  }
}
