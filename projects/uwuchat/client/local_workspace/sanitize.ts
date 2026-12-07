import { CHARACTER_ACCENTS } from "./defaults";
import type {
  LocalCharacter,
  LocalMessage,
  LocalProviderConfig,
  LocalWorkspaceBackup,
} from "./types";

function clampTemp(value: unknown): number {
  const num = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(num)) return 0.8;
  return Math.min(1.4, Math.max(0.1, num));
}

function sanitizeCharacter(raw: unknown, idx: number): LocalCharacter | null {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return null;
  const item = raw as Record<string, unknown>;
  const name = typeof item.name === "string" ? item.name.trim() : "";
  if (!name) return null;
  const id =
    typeof item.id === "string" && item.id.trim()
      ? item.id.trim()
      : `imported-${idx}-${Date.now()}`;
  return {
    id,
    name,
    tagline:
      typeof item.tagline === "string" ? item.tagline : "Custom AI companion",
    systemPrompt: typeof item.systemPrompt === "string" ? item.systemPrompt : "",
    greeting: typeof item.greeting === "string" ? item.greeting : "",
    accent:
      typeof item.accent === "string" && item.accent.startsWith("#")
        ? item.accent
        : CHARACTER_ACCENTS[idx % CHARACTER_ACCENTS.length],
    temperature: clampTemp(item.temperature),
    createdAt:
      typeof item.createdAt === "string" && item.createdAt
        ? item.createdAt
        : new Date().toISOString(),
    isStarter: Boolean(item.isStarter),
  };
}

function sanitizeThreadList(raw: unknown, charId: string): LocalMessage[] {
  if (!Array.isArray(raw)) return [];
  const out: LocalMessage[] = [];
  raw.forEach((entry, idx) => {
    if (!entry || typeof entry !== "object") return;
    const msg = entry as Record<string, unknown>;
    if (typeof msg.content !== "string") return;
    out.push({
      id:
        typeof msg.id === "string" && msg.id
          ? msg.id
          : `imp-${charId}-${idx}`,
      role: msg.role === "user" ? "user" : "assistant",
      content: msg.content,
      createdAt:
        typeof msg.createdAt === "string" && msg.createdAt
          ? msg.createdAt
          : new Date().toISOString(),
      error: Boolean(msg.error),
    });
  });
  return out;
}

export function buildInitialThreads(
  chars: LocalCharacter[],
  existing: Record<string, LocalMessage[]>,
): Record<string, LocalMessage[]> {
  const out = { ...existing };
  for (const c of chars) {
    if (!out[c.id] && typeof c.greeting === "string" && c.greeting.trim()) {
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
  provider?: Partial<LocalProviderConfig>;
} {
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
    if (ch.id in rawThreads) {
      threads[ch.id] = sanitizeThreadList(rawThreads[ch.id], ch.id);
    }
  }
  return {
    characters,
    threads: buildInitialThreads(characters, threads),
    provider: obj.provider,
  };
}
