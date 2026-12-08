/**
 * Adapter between /chat records and server PortableBundle
 * (format "uwuchat.character", schema_version 1).
 * Covers the documented character fields only; never claims AIRBKP1
 * (Argon2id tar archive) compatibility — that format stays Local Node
 * side. Legacy char-*, usr-*, greet-* legacy IDs IDs are preserved as-is.
 */

export interface ChatCharacter {
  id: string;
  name: string;
  tagline?: string;
  systemPrompt?: string;
  greeting?: string;
  updatedAt?: string;
  deletedAt?: string | null;
}

export interface PortableCharacterLike {
  portable_id: string;
  name: string;
  botname?: string;
  bot_personality?: string;
  backstory?: string;
}

export interface PortableBundleLike {
  format: "uwuchat.character";
  schema_version: 1;
  revision: string;
  base_revision?: string | null;
  character: PortableCharacterLike;
}

export function chatToPortable(
  char: ChatCharacter,
  revision: string,
): PortableBundleLike {
  return {
    format: "uwuchat.character",
    schema_version: 1,
    revision,
    base_revision: null,
    character: {
      portable_id: char.id,
      name: char.name,
      botname: char.name,
      bot_personality: char.systemPrompt ?? "",
      backstory: char.tagline ?? "",
    },
  };
}

export function portableToChat(bundle: PortableBundleLike): ChatCharacter {
  if (bundle?.format !== "uwuchat.character") {
    throw new Error("adapter.unsupported_format");
  }
  const c = bundle.character;
  if (!c || !c.portable_id || !c.name) {
    throw new Error("adapter.invalid_character");
  }
  return {
    id: String(c.portable_id),
    name: String(c.name).slice(0, 80),
    tagline: String(c.backstory ?? "").slice(0, 160),
    systemPrompt: String(c.bot_personality ?? "").slice(0, 16000),
    greeting: "",
  };
}

/** v1 plaintext backup stays readable: accept schemaVersion 1 or 2. */
export function isReadableBackupVersion(v: unknown): boolean {
  return v === 1 || v === 2;
}
