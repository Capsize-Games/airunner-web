import type { UserPersona } from "./types";

export const DEFAULT_PERSONA: UserPersona = {
  displayName: "",
  pronouns: "",
  note: "",
};

const KEY = "uwuchat_local_v1_persona";

export function loadPersona(): UserPersona {
  try {
    const raw = window.localStorage.getItem(KEY);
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
      KEY,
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

const DRAFT_PREFIX = "uwuchat_local_v1_draft_";

export function draftKey(characterId: string): string {
  return `${DRAFT_PREFIX}${characterId}`;
}

export function loadDraft(characterId: string): string {
  try {
    return window.localStorage.getItem(draftKey(characterId)) ?? "";
  } catch {
    return "";
  }
}

export function saveDraft(characterId: string, text: string): void {
  try {
    if (!text) window.localStorage.removeItem(draftKey(characterId));
    else window.localStorage.setItem(draftKey(characterId), text.slice(0, 8000));
  } catch {
    // Ignore storage failures; drafts are best-effort.
  }
}
