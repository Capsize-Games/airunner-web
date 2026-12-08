import type { CSSProperties } from "react";
import { useAuth } from "../../../hooks/useAuth";
import { CODE_MODE_SLUGS, type CodeModeSlug } from "../../../api/codeMode";

export interface SlashMenuOption {
  key: string;
  command: string;
  description: string;
  kind: "discovery" | "mode";
  modeSlug?: CodeModeSlug | null;
}

export interface SlashExecResult {
  handled: boolean;
  ok: boolean;
  message: string;
}

export const AUTH_DISCOVERY_COMMANDS: readonly SlashMenuOption[] = [
  { key: "help", command: "/help", description: "Show available slash commands", kind: "discovery" },
  { key: "skills", command: "/skills", description: "Inspect loaded skills (read-only)", kind: "discovery" },
  { key: "mcp", command: "/mcp", description: "Inspect MCP runtime status (read-only)", kind: "discovery" },
  { key: "tools", command: "/tools", description: "Inspect tool runtime policy (read-only)", kind: "discovery" },
];

const DISCOVERY_TEXT: Record<string, string> = {
  skills: "Skills (read-only): companion dialogue active; no local workspace skills invoked.",
  mcp: "MCP (read-only): no client-side MCP servers attached in authenticated chat.",
  tools: "Tools (read-only): discovery only — tool execution and permissions stay server-governed.",
};

export function buildSlashOptions(input: string, isSuperuser: boolean): SlashMenuOption[] {
  const options: SlashMenuOption[] = [...AUTH_DISCOVERY_COMMANDS];
  if (isSuperuser) {
    options.push({ key: "mode-off", command: "/mode off", description: "Normal companion persona — no coding tools", kind: "mode", modeSlug: null });
    for (const slug of CODE_MODE_SLUGS) {
      options.push({ key: `mode-${slug}`, command: `/mode ${slug}`, description: `Switch conversation code mode to ${slug}`, kind: "mode", modeSlug: slug });
    }
  }
  const trimmed = input.trimStart().toLowerCase();
  if (!trimmed.startsWith("/") || trimmed === "/") return options;
  return options.filter((opt) => opt.command.toLowerCase().startsWith(trimmed));
}

export function executeAuthSlashCommand(
  rawInput: string,
  opts: { isSuperuser: boolean; onSelectCodeMode: (mode: CodeModeSlug | null) => void },
): SlashExecResult {
  const trimmed = rawInput.trim();
  if (!trimmed.startsWith("/")) return { handled: false, ok: false, message: "" };
  const spaceAt = trimmed.indexOf(" ");
  const cmd = (spaceAt < 0 ? trimmed.slice(1) : trimmed.slice(1, spaceAt)).trim().toLowerCase();
  const arg = spaceAt < 0 ? "" : trimmed.slice(spaceAt + 1).trim();

  if (cmd === "help") {
    const suffix = opts.isSuperuser ? ", /mode <slug>, /mode off" : "";
    return { handled: true, ok: true, message: `Commands (read-only): /help, /skills, /mcp, /tools${suffix}` };
  }
  if (cmd in DISCOVERY_TEXT) {
    return { handled: true, ok: true, message: DISCOVERY_TEXT[cmd] };
  }
  if (cmd === "mode") {
    if (!opts.isSuperuser) return { handled: true, ok: false, message: "Superuser privileges required for /mode." };
    const lowerArg = arg.toLowerCase();
    if (lowerArg === "off") {
      opts.onSelectCodeMode(null);
      return { handled: true, ok: true, message: "Code mode turned off." };
    }
    if ((CODE_MODE_SLUGS as readonly string[]).includes(lowerArg)) {
      opts.onSelectCodeMode(lowerArg as CodeModeSlug);
      return { handled: true, ok: true, message: `Code mode set to ${lowerArg}.` };
    }
    return { handled: true, ok: false, message: `Usage: /mode off | /mode <${CODE_MODE_SLUGS.join(" | ")}>` };
  }
  return { handled: true, ok: false, message: `Unknown command "/${cmd}". Try /help.` };
}

const triggerStyle: CSSProperties = {
  background: "transparent", border: "1px solid rgba(255, 255, 255, 0.14)",
  color: "var(--theme-text-secondary)", borderRadius: 6, padding: "2px 7px",
  fontSize: "0.75rem", cursor: "pointer",
};
const menuStyle: CSSProperties = {
  position: "absolute", bottom: "100%", left: 0, marginBottom: 6, minWidth: 260,
  maxWidth: 340, maxHeight: 220, overflowY: "auto",
  background: "var(--theme-panel-bg, #1a1a2e)", border: "1px solid rgba(255, 255, 255, 0.16)",
  borderRadius: 8, padding: 4, zIndex: 50, boxShadow: "0 8px 20px rgba(0, 0, 0, 0.35)",
};
const itemStyle: CSSProperties = {
  display: "flex", flexDirection: "column", width: "100%", textAlign: "left",
  background: "transparent", border: "none", color: "var(--theme-text)",
  padding: "5px 8px", borderRadius: 5, cursor: "pointer",
};

interface Props {
  input: string;
  open: boolean;
  onToggle: () => void;
  onClose: () => void;
  onExecute: (command: string) => void;
  notice: string | null;
  onDismissNotice: () => void;
  codeModeActive: boolean;
  codeModeSlug: CodeModeSlug;
  loading?: boolean;
}

export default function AuthSlashCommandMenu({
  input, open, onToggle, onClose, onExecute, notice, onDismissNotice,
  codeModeActive, codeModeSlug, loading = false,
}: Props) {
  const { user } = useAuth();
  const isSuperuser = Boolean(user?.is_superuser);
  const typingSlash = input.trimStart().startsWith("/") && !input.includes("\n");
  const isOpen = open || typingSlash;
  const options = buildSlashOptions(typingSlash ? input : "", isSuperuser);

  return (
    <div style={{ position: "relative", display: "inline-flex", alignItems: "center" }}>
      <button type="button" disabled={loading} onClick={onToggle} aria-label="Slash commands"
        aria-expanded={isOpen} title="Slash commands (/help, /skills, /mcp, /tools)" style={triggerStyle}>
        /
      </button>
      {isOpen && (
        <div role="listbox" aria-label="Slash commands" style={menuStyle}>
          {isSuperuser && codeModeActive && (
            <div style={{ fontSize: "0.7rem", padding: "4px 8px", color: "var(--theme-text-secondary)", borderBottom: "1px solid rgba(255, 255, 255, 0.08)" }}>
              Active mode: {codeModeSlug}
            </div>
          )}
          {options.length === 0 ? (
            <div style={{ fontSize: "0.75rem", padding: "6px 8px" }}>No matching slash commands. Try /help.</div>
          ) : options.map((opt) => (
            <button key={opt.key} type="button" role="option" aria-selected={false} style={itemStyle}
              onClick={() => { onExecute(opt.command); onClose(); }}>
              <span style={{ fontSize: "0.78rem", fontWeight: 600 }}>{opt.command}</span>
              <span style={{ fontSize: "0.7rem", color: "var(--theme-text-secondary)" }}>{opt.description}</span>
            </button>
          ))}
        </div>
      )}
      {notice && (
        <div role="status" style={{ ...menuStyle, marginBottom: isOpen ? 232 : 6, maxWidth: 420, padding: "6px 10px", fontSize: "0.76rem", display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, zIndex: 49 }}>
          <span>{notice}</span>
          <button type="button" onClick={onDismissNotice} aria-label="Dismiss command output"
            style={{ background: "transparent", border: "none", color: "var(--theme-text-secondary)", cursor: "pointer", fontSize: "0.8rem" }}>
            ✕
          </button>
        </div>
      )}
    </div>
  );
}
