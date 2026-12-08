import { CHARACTER_ACCENTS, EMPTY_TOOL_PERMISSIONS } from "./defaults";
import { messageText } from "./types";
import { sanitizeFacts, sanitizeSummaries } from "./sanitizeMemory";
import type {
  ExampleDialogue,
  LocalCharacter,
  LocalMessage,
  LocalWorkspaceBackup,
  MemoryFact,
  MessagePart,
  ThreadSummary,
} from "./types";

const MAX_IMPORT_CHARS = 5_000_000;
const MAX_CHARACTERS = 200;
const MAX_MESSAGES_PER_THREAD = 2000;
const MAX_TEXT_PART = 64_000;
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

function cleanText(raw: unknown): string {
  return typeof raw === "string" ? raw.slice(0, MAX_TEXT_PART) : "";
}

function sanitizePart(raw: unknown): MessagePart | null {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return null;
  const p = raw as Record<string, unknown>;
  if (p.kind === "text") {
    return { kind: "text", text: cleanText(p.text) };
  }
  if (p.kind === "image" || p.kind === "file") {
    const blobId = typeof p.blobId === "string" ? p.blobId : "";
    const mime = typeof p.mime === "string" ? p.mime.slice(0, 128) : "";
    const name = typeof p.name === "string" ? p.name.slice(0, 256) : "";
    if (!blobId || RESERVED_IDS.has(blobId) || !mime) return null;
    if (p.kind === "image") {
      return { kind: "image", blobId, mime, name: name || undefined };
    }
    if (!name) return null;
    return { kind: "file", blobId, name, mime };
  }
  if (p.kind === "tool_call" || p.kind === "tool_result") {
    const callId = typeof p.callId === "string" ? p.callId.slice(0, 96) : "";
    const name = typeof p.name === "string" ? p.name.slice(0, 128) : "";
    if (!callId || !name) return null;
    if (p.kind === "tool_call") {
      return { kind: "tool_call", callId, name, args: cleanText(p.args) };
    }
    const out: MessagePart = {
      kind: "tool_result",
      callId,
      name,
      output: cleanText(p.output),
    };
    if (typeof p.error === "string") out.error = p.error.slice(0, 2000);
    if (Array.isArray(p.sources)) {
      out.sources = p.sources
        .filter((s): s is string => typeof s === "string")
        .map((s) => s.slice(0, 2000))
        .slice(0, 20);
    }
    return out;
  }
  return null;
}

function sanitizeMessage(raw: unknown, charId: string, idx: number): LocalMessage | null {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return null;
  const msg = raw as Record<string, unknown> & { content?: unknown };
  const role = msg.role === "user" ? "user" : "assistant";
  let parts: MessagePart[];
  if (Array.isArray(msg.parts)) {
    parts = msg.parts
      .map(sanitizePart)
      .filter((p): p is MessagePart => p !== null)
      .slice(0, 32);
    if (!parts.length) return null;
  } else if (typeof msg.content === "string") {
    parts = [{ kind: "text", text: msg.content.slice(0, MAX_TEXT_PART) }];
  } else {
    return null;
  }
  const createdAt =
    typeof msg.createdAt === "string" && msg.createdAt
      ? msg.createdAt
      : new Date().toISOString();
  const out: LocalMessage = {
    id: safeId(msg.id, `imp-${charId}`, idx),
    role,
    parts,
    createdAt,
  };
  if (typeof msg.reasoning === "string") {
    out.reasoning = msg.reasoning.slice(0, MAX_TEXT_PART);
  }
  for (const key of ["updatedAt", "editedAt", "deletedAt"] as const) {
    if (typeof msg[key] === "string" && msg[key]) out[key] = msg[key];
  }
  for (const key of ["parentId", "branchId"] as const) {
    const val = typeof msg[key] === "string" ? msg[key].trim() : "";
    if (val && !RESERVED_IDS.has(val) && val.length <= 96) out[key] = val;
  }
  if (typeof msg.error === "boolean") out.error = msg.error;
  return out;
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

function sanitizeCharacter(raw: unknown, idx: number): LocalCharacter | null {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return null;
  const item = raw as Record<string, unknown>;
  const name = typeof item.name === "string" ? item.name.trim() : "";
  if (!name) return null;
  const accent =
    typeof item.accent === "string" && HEX_COLOR_RE.test(item.accent.trim())
      ? item.accent.trim()
      : CHARACTER_ACCENTS[idx % CHARACTER_ACCENTS.length];
  const perms =
    item.toolPermissions && typeof item.toolPermissions === "object"
      ? (item.toolPermissions as Record<string, unknown>)
      : {};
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
    toolPermissions: {
      browserTools: perms.browserTools === true,
      codeExecution: perms.codeExecution === true,
    },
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
    toolPermissions: char.toolPermissions ?? { ...EMPTY_TOOL_PERMISSIONS },
    updatedAt: char.updatedAt ?? char.createdAt,
    deletedAt: char.deletedAt ?? undefined,
  };
}

function sanitizeThreadList(raw: unknown, charId: string): LocalMessage[] {
  if (!Array.isArray(raw)) return [];
  const out: LocalMessage[] = [];
  raw.slice(0, MAX_MESSAGES_PER_THREAD).forEach((entry, idx) => {
    const msg = sanitizeMessage(entry, charId, idx);
    if (msg) out.push(msg);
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
    if (
      !Object.prototype.hasOwnProperty.call(out, c.id) &&
      typeof c.greeting === "string" &&
      c.greeting.trim()
    ) {
      out[c.id] = [
        {
          id: `greet-${c.id}`,
          role: "assistant",
          parts: [{ kind: "text", text: c.greeting }],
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
  memories: MemoryFact[];
  summaries: ThreadSummary[];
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
  const version: unknown = (parsed as { schemaVersion?: unknown }).schemaVersion;
  if (version !== undefined && version !== 1 && version !== 2) {
    throw new Error("Unsupported backup schema version.");
  }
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
  const ids = new Set(characters.map((c) => c.id));
  return {
    characters,
    threads: buildInitialThreads(characters, threads),
    memories: sanitizeFacts(obj.memories).filter((f) => ids.has(f.characterId)),
    summaries: sanitizeSummaries(obj.summaries).filter((s) =>
      ids.has(s.characterId),
    ),
  };
}

export function threadToExportText(thread: LocalMessage[]): string {
  return thread
    .filter((m) => !m.deletedAt)
    .map((m) => `${m.role}: ${messageText(m)}`)
    .join("\n");
}
