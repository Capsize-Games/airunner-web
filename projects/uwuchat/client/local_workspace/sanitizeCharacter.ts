import { CHARACTER_ACCENTS, EMPTY_TOOL_PERMISSIONS } from "./defaults";
import type {
  ExampleDialogue,
  LocalCharacter,
  ToolPermissions,
} from "./types";

const HEX_COLOR_RE = /^#[0-9a-fA-F]{6}$/;
export const RESERVED_IDS = new Set(["__proto__", "constructor", "prototype"]);

export function safeId(raw: unknown, prefix: string, idx: number): string {
  const candidate = typeof raw === "string" ? raw.trim() : "";
  if (!candidate || RESERVED_IDS.has(candidate) || candidate.length > 96) {
    return `${prefix}-${idx}-${Date.now()}`;
  }
  return candidate;
}

function clampTemp(value: unknown): number {
  const num = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(num)) return 0.8;
  return Math.min(1.4, Math.max(0.1, num));
}

function sanitizeDialogues(raw: unknown): ExampleDialogue[] {
  if (!Array.isArray(raw)) return [];
  const out: ExampleDialogue[] = [];
  for (const entry of raw.slice(0, 20)) {
    if (!entry || typeof entry !== "object" || Array.isArray(entry)) continue;
    const pair = entry as Record<string, unknown>;
    if (typeof pair.user !== "string" || typeof pair.assistant !== "string") {
      continue;
    }
    const user = pair.user.trim().slice(0, 2000);
    const assistant = pair.assistant.trim().slice(0, 2000);
    if (user && assistant) out.push({ user, assistant });
  }
  return out;
}

function sanitizeLore(raw: unknown): string[] {
  if (!Array.isArray(raw)) return [];
  const out: string[] = [];
  for (const entry of raw.slice(0, 50)) {
    if (typeof entry !== "string") continue;
    const line = entry.trim().slice(0, 1000);
    if (line) out.push(line);
  }
  return out;
}

function sanitizeIdRef(raw: unknown): string | undefined {
  if (typeof raw !== "string") return undefined;
  const clean = raw.trim();
  if (!clean || RESERVED_IDS.has(clean) || clean.length > 96) return undefined;
  return clean;
}

/** Migrate legacy `{ browserTools?, codeExecution? }` to v2 ToolPermissions. */
export function normalizeToolPermissions(raw: unknown): ToolPermissions {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
    return { ...EMPTY_TOOL_PERMISSIONS };
  }
  const p = raw as Record<string, unknown>;
  return {
    allowNetwork:
      typeof p.allowNetwork === "boolean"
        ? p.allowNetwork
        : Boolean(p.browserTools),
    allowExec:
      typeof p.allowExec === "boolean"
        ? p.allowExec
        : Boolean(p.codeExecution),
    allowMemory: p.allowMemory === true,
    allowImage: p.allowImage === true,
  };
}

export function sanitizeCharacter(
  raw: unknown,
  idx: number,
): LocalCharacter | null {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return null;
  const item = raw as Record<string, unknown>;
  const name = typeof item.name === "string" ? item.name.trim() : "";
  if (!name) return null;
  const accent =
    typeof item.accent === "string" && HEX_COLOR_RE.test(item.accent.trim())
      ? item.accent.trim()
      : CHARACTER_ACCENTS[idx % CHARACTER_ACCENTS.length];
  return {
    id: safeId(item.id, "imported", idx),
    name: name.slice(0, 80),
    tagline:
      typeof item.tagline === "string"
        ? item.tagline.slice(0, 160)
        : "Custom AI companion",
    systemPrompt:
      typeof item.systemPrompt === "string"
        ? item.systemPrompt.slice(0, 16_000)
        : "",
    greeting:
      typeof item.greeting === "string" ? item.greeting.slice(0, 8000) : "",
    accent,
    temperature: clampTemp(item.temperature),
    createdAt:
      typeof item.createdAt === "string" && item.createdAt
        ? item.createdAt
        : new Date().toISOString(),
    isStarter: Boolean(item.isStarter),
    avatarBlobId: sanitizeIdRef(item.avatarBlobId),
    voiceId:
      typeof item.voiceId === "string"
        ? item.voiceId.trim().slice(0, 120) || undefined
        : undefined,
    exampleDialogues: sanitizeDialogues(item.exampleDialogues),
    lore: sanitizeLore(item.lore),
    toolPermissions: normalizeToolPermissions(item.toolPermissions),
    updatedAt:
      typeof item.updatedAt === "string" && item.updatedAt
        ? item.updatedAt
        : new Date().toISOString(),
    deletedAt:
      typeof item.deletedAt === "string" && item.deletedAt
        ? item.deletedAt
        : undefined,
  };
}

/** Fill empty v2 defaults for characters stored before CharacterCard v2. */
export function migrateLocalCharacter(char: LocalCharacter): LocalCharacter {
  return {
    ...char,
    avatarBlobId: char.avatarBlobId ?? undefined,
    voiceId: char.voiceId ?? undefined,
    exampleDialogues: char.exampleDialogues ?? [],
    lore: char.lore ?? [],
    toolPermissions: normalizeToolPermissions(char.toolPermissions),
    updatedAt: char.updatedAt ?? char.createdAt,
    deletedAt: char.deletedAt ?? undefined,
  };
}
