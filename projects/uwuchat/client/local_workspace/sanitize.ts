import {
  RESERVED_IDS,
  migrateLocalCharacter,
  normalizeToolPermissions,
  safeId,
  sanitizeCharacter,
} from "./sanitizeCharacter";
import { sanitizeFacts, sanitizeSummaries } from "./sanitizeMemory";
import { messageText } from "./types";
import type {
  LocalCharacter,
  LocalMessage,
  LocalWorkspaceBackup,
  MemoryFact,
  MessagePart,
  MessageUsage,
  ThreadSummary,
} from "./types";

export { migrateLocalCharacter, normalizeToolPermissions };

const MAX_IMPORT_CHARS = 5_000_000;
const MAX_CHARACTERS = 200;
const MAX_MESSAGES_PER_THREAD = 2000;
const MAX_TEXT_PART = 64_000;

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

function sanitizeUsage(raw: unknown): MessageUsage | undefined {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return undefined;
  const u = raw as Record<string, unknown>;
  const pt =
    typeof u.promptTokens === "number" &&
    Number.isFinite(u.promptTokens) &&
    u.promptTokens >= 0
      ? Math.floor(u.promptTokens)
      : undefined;
  const ct =
    typeof u.completionTokens === "number" &&
    Number.isFinite(u.completionTokens) &&
    u.completionTokens >= 0
      ? Math.floor(u.completionTokens)
      : undefined;
  if (pt === undefined && ct === undefined) return undefined;
  const usage: MessageUsage = {};
  if (pt !== undefined) usage.promptTokens = pt;
  if (ct !== undefined) usage.completionTokens = ct;
  return usage;
}

function sanitizeMessage(
  raw: unknown,
  charId: string,
  idx: number,
): LocalMessage | null {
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
  const usage = sanitizeUsage(msg.usage);
  if (usage) out.usage = usage;
  return out;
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
