/**
 * Adapter between `/chat` CharacterCard v2 records and server `PortableBundle`
 * (`format: "uwuchat.character"`, `schema_version: 1`).
 *
 * Emits strict server-compatible UUID `portable_id` and 64-hex SHA-256
 * `revision`, while preserving legacy `char-*` / `*-starter` IDs and all v2
 * card fields via `identity_core.uwuchat_v2`.
 */

import { normalizeToolPermissions } from "./sanitizeCharacter";
import { sha256Hex } from "./sha256";
import type { ExampleDialogue, ToolPermissions } from "./types";

const UUID_RE =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const HEX64_RE = /^[0-9a-f]{64}$/i;

export interface ChatCharacter {
  id: string;
  name: string;
  tagline?: string;
  systemPrompt?: string;
  greeting?: string;
  accent?: string;
  temperature?: number;
  avatarBlobId?: string;
  voiceId?: string;
  exampleDialogues?: ExampleDialogue[];
  lore?: string[];
  toolPermissions?: ToolPermissions;
  updatedAt?: string;
  deletedAt?: string | null;
}

export interface PortableCharacterLike {
  portable_id: string;
  name: string;
  botname?: string;
  bot_personality?: string;
  backstory?: string;
  gender?: string;
  species?: string | null;
  identity_core?: Record<string, unknown> | string | null;
}

export interface PortableBundleLike {
  format: "uwuchat.character";
  schema_version: 1;
  revision: string;
  base_revision?: string | null;
  character: PortableCharacterLike;
}

/** Deterministic UUIDv4-formatted UUID for legacy non-UUID local IDs. */
export function toPortableUuid(localId: string): string {
  const trimmed = localId.trim();
  if (UUID_RE.test(trimmed)) return trimmed.toLowerCase();
  const hex = sha256Hex(`uwuchat:character:${trimmed}`);
  const variant = ((parseInt(hex.slice(16, 18), 16) & 0x3f) | 0x80)
    .toString(16)
    .padStart(2, "0");
  return [
    hex.slice(0, 8),
    hex.slice(8, 12),
    `4${hex.slice(13, 16)}`,
    `${variant}${hex.slice(18, 20)}`,
    hex.slice(20, 32),
  ].join("-");
}

export function computePortableRevision(
  char: ChatCharacter,
  seed = "",
): string {
  return sha256Hex(JSON.stringify({ char, seed }));
}

export function chatToPortable(
  char: ChatCharacter,
  revision?: string,
): PortableBundleLike {
  const cleanRev =
    typeof revision === "string" && HEX64_RE.test(revision.trim())
      ? revision.trim().toLowerCase()
      : computePortableRevision(char, revision ?? "");
  return {
    format: "uwuchat.character",
    schema_version: 1,
    revision: cleanRev,
    base_revision: null,
    character: {
      portable_id: toPortableUuid(char.id),
      name: char.name,
      botname: char.name,
      bot_personality: char.systemPrompt ?? "",
      backstory: char.tagline ?? "",
      identity_core: {
        uwuchat_v2: {
          localId: char.id,
          greeting: char.greeting ?? "",
          accent: char.accent,
          temperature: char.temperature,
          avatarBlobId: char.avatarBlobId,
          voiceId: char.voiceId,
          exampleDialogues: char.exampleDialogues ?? [],
          lore: char.lore ?? [],
          toolPermissions: normalizeToolPermissions(char.toolPermissions),
          updatedAt: char.updatedAt,
          deletedAt: char.deletedAt ?? null,
        },
      },
    },
  };
}

function readV2Meta(
  identityCore: PortableCharacterLike["identity_core"],
): Record<string, unknown> {
  if (!identityCore || typeof identityCore !== "object") return {};
  const v2 = (identityCore as Record<string, unknown>).uwuchat_v2;
  if (!v2 || typeof v2 !== "object" || Array.isArray(v2)) return {};
  return v2 as Record<string, unknown>;
}

export function portableToChat(bundle: PortableBundleLike): ChatCharacter {
  if (bundle?.format !== "uwuchat.character") {
    throw new Error("adapter.unsupported_format");
  }
  const c = bundle.character;
  if (!c || !c.portable_id || !c.name) {
    throw new Error("adapter.invalid_character");
  }
  const v2 = readV2Meta(c.identity_core);
  const id =
    typeof v2.localId === "string" && v2.localId.trim()
      ? v2.localId.trim()
      : String(c.portable_id);
  return {
    id,
    name: String(c.name).slice(0, 80),
    tagline: String(c.backstory ?? "").slice(0, 160),
    systemPrompt: String(c.bot_personality ?? "").slice(0, 16000),
    greeting: typeof v2.greeting === "string" ? v2.greeting.slice(0, 8000) : "",
    accent: typeof v2.accent === "string" ? v2.accent : undefined,
    temperature:
      typeof v2.temperature === "number" && Number.isFinite(v2.temperature)
        ? v2.temperature
        : undefined,
    avatarBlobId:
      typeof v2.avatarBlobId === "string" ? v2.avatarBlobId : undefined,
    voiceId: typeof v2.voiceId === "string" ? v2.voiceId : undefined,
    exampleDialogues: Array.isArray(v2.exampleDialogues)
      ? (v2.exampleDialogues as ExampleDialogue[])
      : [],
    lore: Array.isArray(v2.lore) ? (v2.lore as string[]) : [],
    toolPermissions: v2.toolPermissions
      ? normalizeToolPermissions(v2.toolPermissions)
      : undefined,
    updatedAt: typeof v2.updatedAt === "string" ? v2.updatedAt : undefined,
    deletedAt:
      typeof v2.deletedAt === "string" || v2.deletedAt === null
        ? v2.deletedAt
        : undefined,
  };
}

/** v1 plaintext backup stays readable: accept schemaVersion 1 or 2. */
export function isReadableBackupVersion(v: unknown): boolean {
  return v === 1 || v === 2;
}
