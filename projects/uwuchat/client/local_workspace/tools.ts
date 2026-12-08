/**
 * Slash-command registry for /chat (issue #21).
 * Pure: no network, no DOM, no LLM calls. Unknown commands are local
 * errors and must never reach the LLM layer.
 */

export type SlashCommandName =
  | "help"
  | "skills"
  | "mcp"
  | "tools"
  | "search"
  | "image"
  | "remember"
  | "forget";

export interface SlashCommandDef {
  name: SlashCommandName;
  hint: string;
  takesArg: boolean;
  networked: boolean;
}

export const SLASH_COMMANDS: SlashCommandDef[] = [
  { name: "help", hint: "/help", takesArg: false, networked: false },
  { name: "skills", hint: "/skills", takesArg: false, networked: false },
  { name: "mcp", hint: "/mcp", takesArg: false, networked: false },
  { name: "tools", hint: "/tools", takesArg: false, networked: false },
  { name: "search", hint: "/search <query>", takesArg: true, networked: true },
  { name: "image", hint: "/image <prompt>", takesArg: true, networked: false },
  { name: "remember", hint: "/remember <fact>", takesArg: true, networked: false },
  { name: "forget", hint: "/forget <fact>", takesArg: true, networked: false },
];

export interface ParsedSlash {
  ok: boolean;
  name: SlashCommandName | null;
  arg: string;
  error: string;
}

function findCommand(word: string): SlashCommandDef | null {
  const lower = word.toLowerCase();
  for (const def of SLASH_COMMANDS) {
    if (def.name === lower) return def;
  }
  return null;
}

export function parseSlashInput(text: string): ParsedSlash | null {
  if (!text.startsWith("/")) return null;
  const spaceAt = text.indexOf(" ");
  const word = (spaceAt < 0 ? text.slice(1) : text.slice(1, spaceAt)).trim();
  const arg = spaceAt < 0 ? "" : text.slice(spaceAt + 1).trim();
  const def = findCommand(word);
  if (!def) {
    return { ok: false, name: null, arg, error: `unknown_command:${word}` };
  }
  if (def.takesArg && !arg) {
    return { ok: false, name: def.name, arg, error: `missing_arg:${def.name}` };
  }
  return { ok: true, name: def.name, arg, error: "" };
}

/** Prefix autocomplete built from runtime registry state. */
export function suggestSlashCommands(prefix: string): SlashCommandDef[] {
  if (!prefix.startsWith("/")) return [];
  const needle = prefix.slice(1).toLowerCase();
  return SLASH_COMMANDS.filter((d) => d.name.startsWith(needle));
}

/**
 * Per-character tool permissions (additive: characters from older
 * schemas simply lack this field and get default-deny).
 */
export interface ToolPermissions {
  allowNetwork?: boolean;
  allowExec?: boolean;
  allowMemory?: boolean;
  allowImage?: boolean;
}

export type CharacterLike = {
  toolPermissions?: ToolPermissions | null;
} & Record<string, unknown>;

export function defaultDeny(perm: ToolPermissions | null | undefined): boolean {
  return !perm;
}

export function canUseNetworkedTool(char: CharacterLike | null): boolean {
  return char?.toolPermissions?.allowNetwork === true;
}

export function canUseExecTool(char: CharacterLike | null): boolean {
  return char?.toolPermissions?.allowExec === true;
}

export function canUseMemoryTool(char: CharacterLike | null): boolean {
  if (!char) return false;
  if (!char.toolPermissions) return true;
  return char.toolPermissions.allowMemory !== false;
}

export function canUseImageTool(char: CharacterLike | null): boolean {
  if (!char) return false;
  if (!char.toolPermissions) return true;
  return char.toolPermissions.allowImage !== false;
}

/**
 * Authenticated-mode CodeModePicker replacement policy (issue #21).
 * The picker (user.is_superuser-gated) is retired as a user-facing mode
 * dropdown; internal read-only vs writable HeadlessCode policies stay.
 */
export type CodeModeSlug =
  | "code"
  | "architect"
  | "ask"
  | "debug"
  | "orchestrator"
  | "planning"
  | "zoo-audit"
  | "script-agent"
  | "qa-agent"
  | "reviewer";

const WRITABLE_MODES: ReadonlySet<CodeModeSlug> = new Set<CodeModeSlug>([
  "code",
  "debug",
  "orchestrator",
]);

export function codeModeAllowsWrite(mode: CodeModeSlug): boolean {
  return WRITABLE_MODES.has(mode);
}

export function codeModeRequiresSuperuser(): boolean {
  return true;
}
