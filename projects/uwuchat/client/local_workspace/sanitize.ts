import { CHARACTER_ACCENTS } from "./defaults";
import type {
  LocalCharacter,
  LocalMessage,
  LocalWorkspaceBackup,
} from "./types";

const MAX_IMPORT_CHARS = 5_000_000;
const MAX_CHARACTERS = 200;
const MAX_MESSAGES_PER_THREAD = 2000;
const HEX_COLOR_RE = /^#[0-9a-fA-F]{6}$/;
const RESERVED_IDS = new Set(["__proto__", "constructor", "prototype"]);

function clampTemp(value: unknown): number {
  const num = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(num)) return 0.8;
  return Math.min(1.4, Math.max(0.1, num));
}

function safeId(raw: unknown, prefix: string, idx: number): string {
  const candidate = typeof raw === "string" ? raw.trim() : "";
  if (!candidate || RESERVED_IDS.has(candidate) || candidate.length > 96) {
    return `${prefix}-${idx}-${Date.now()}`;
  }
  return candidate;
}

function sanitizeCharacter(raw: unknown, idx: number): LocalCharacter | null {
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
    ...(typeof item.voiceId === "string" && item.voiceId.trim()
      ? { voiceId: item.voiceId.slice(0, 120) }
      : {}),
  };
}

function sanitizeThreadList(raw: unknown, charId: string): LocalMessage[] {
  if (!Array.isArray(raw)) return [];
  const out: LocalMessage[] = [];
  raw.slice(0, MAX_MESSAGES_PER_THREAD).forEach((entry, idx) => {
    if (!entry || typeof entry !== "object" || Array.isArray(entry)) return;
    const msg = entry as Record<string, unknown>;
    if (typeof msg.content !== "string") return;
    const clean = msg.content.slice(0, 32000);
    const reasoning =
      typeof msg.reasoning === "string" ? msg.reasoning.slice(0, 16000) : "";
    out.push({
      id: safeId(msg.id, `imp-${charId}`, idx),
      role: msg.role === "user" ? "user" : "assistant",
      content: clean,
      createdAt:
        typeof msg.createdAt === "string" && msg.createdAt
          ? msg.createdAt
          : new Date().toISOString(),
      error: Boolean(msg.error),
      ...(reasoning ? { reasoning } : {}),
    });
  });
  return out;
}

export function buildInitialThreads(
  chars: LocalCharacter[],
  existing: Record<string, LocalMessage[]>,
): Record<string, LocalMessage[]> {
  const out: Record<string, LocalMessage[]> = {};
  for (const [k, v] of Object.entries(existing)) {
    if (!RESERVED_IDS.has(k) && Array.isArray(v)) out[k] = v;
  }
  for (const c of chars) {
    if (!Object.prototype.hasOwnProperty.call(out, c.id) &&
        typeof c.greeting === "string" &&
        c.greeting.trim()) {
      out[c.id] = [
        {
          id: `greet-${c.id}`,
          role: "assistant",
          content: c.greeting,
          createdAt: c.createdAt,
        },
      ];
    }
  }
  return out;
}

export function normalizeImportedWorkspace(raw: string): {
  characters: LocalCharacter[];
  threads: Record<string, LocalMessage[]>;
} {
  if (raw.length > MAX_IMPORT_CHARS) {
    throw new Error("Backup file exceeds the 5 MB safety limit.");
  }
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    throw new Error("Could not parse backup file as valid JSON.");
  }
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    throw new Error("Backup file has an invalid structure.");
  }
  const obj = parsed as Partial<LocalWorkspaceBackup>;
  if (!Array.isArray(obj.characters)) {
    throw new Error("Backup file does not contain any UwUChat characters.");
  }
  const characters = obj.characters
    .slice(0, MAX_CHARACTERS)
    .map((item, idx) => sanitizeCharacter(item, idx))
    .filter((item): item is LocalCharacter => item !== null);
  if (!characters.length) {
    throw new Error("Backup file does not contain any valid UwUChat characters.");
  }
  const rawThreads =
    obj.threads && typeof obj.threads === "object" && !Array.isArray(obj.threads)
      ? (obj.threads as Record<string, unknown>)
      : {};
  const threads: Record<string, LocalMessage[]> = {};
  for (const ch of characters) {
    if (Object.prototype.hasOwnProperty.call(rawThreads, ch.id)) {
      threads[ch.id] = sanitizeThreadList(rawThreads[ch.id], ch.id);
    }
  }
  return {
    characters,
    threads: buildInitialThreads(characters, threads),
  };
}
