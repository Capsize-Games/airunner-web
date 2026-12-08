import type { DirectChatMessage } from "./directChatHttp";
import { FALLBACK_CONTEXT_LENGTH, resolveContextBudget } from "./modelCapabilities";
import { messageText } from "./types";
import type {
  LocalCharacter,
  LocalMessage,
  ModelCapabilities,
} from "./types";

/** Conservative fixed budgets so media/tool content cannot blow the window. */
export const IMAGE_PART_TOKENS = 1024;
export const TOOL_OUTPUT_MAX_CHARS = 2000;

export function estimateTokens(text: string): number {
  if (!text) return 0;
  return Math.max(1, Math.ceil(text.length / 4));
}

export function truncateToolOutput(output: string): string {
  if (output.length <= TOOL_OUTPUT_MAX_CHARS) return output;
  return `${output.slice(0, TOOL_OUTPUT_MAX_CHARS)}…[truncated]`;
}

/**
 * Minimal read-view over current (v1 `content`) and future (v2 `parts`)
 * messages. The canonical v2 shape is owned by the storage group; this
 * module only reads through optional chaining with safe fallbacks.
 */
type ReadableMessage = LocalMessage & {
  parts?: ReadonlyArray<{
    kind?: unknown;
    text?: unknown;
    output?: unknown;
  }>;
  reasoning?: unknown;
};

export function messageTextOf(msg: LocalMessage): string {
  const v2 = msg as ReadableMessage;
  if (Array.isArray(v2.parts)) {
    const chunks: string[] = [];
    for (const part of v2.parts) {
      if (!part || typeof part !== "object") continue;
      if (part.kind === "text" && typeof part.text === "string") {
        chunks.push(part.text);
      } else if (part.kind === "image") {
        chunks.push(`[image part ~${IMAGE_PART_TOKENS} tokens]`);
      } else if (part.kind === "tool_result" && typeof part.output === "string") {
        chunks.push(truncateToolOutput(part.output));
      }
    }
    const joined = chunks.join("\n").trim();
    if (joined) return joined;
  }
  return messageText(msg);
}

export interface ContextInput {
  character: LocalCharacter;
  history: LocalMessage[];
  persona?: string;
  pinnedFacts?: string[];
  summary?: string;
  retrievedFacts?: string[];
  modelId?: string;
  capabilities?: ModelCapabilities[];
  contextLength?: number;
  contextOverride?: number;
}

export interface AssembledContext {
  messages: DirectChatMessage[];
  estimatedTokens: number;
  budget: number;
  droppedMessages: number;
  usedSummary: boolean;
  usedFactCount: number;
}

function resolveBudget(input: ContextInput): number {
  return resolveContextBudget({
    capabilities: input.capabilities,
    modelId: input.modelId,
    override: input.contextOverride,
    fallback: input.contextLength ?? FALLBACK_CONTEXT_LENGTH,
  });
}

function cardSections(character: LocalCharacter): string[] {
  const sections: string[] = [];
  const dialogues = character.exampleDialogues ?? [];
  const lore = character.lore ?? [];
  if (dialogues.length > 0) {
    const lines = dialogues
      .slice(0, 6)
      .map((d) => `User: ${d.user}\n${character.name}: ${d.assistant}`);
    sections.push(`Example dialogue:\n${lines.join("\n---\n")}`);
  }
  if (lore.length > 0) {
    sections.push(`Lore:\n${lore.slice(0, 12).join("\n")}`);
  }
  return sections;
}

export function assembleContext(input: ContextInput): AssembledContext {
  const budget = resolveBudget(input);
  const head: DirectChatMessage[] = [];
  const pushHead = (role: DirectChatMessage["role"], content: string) => {
    const text = content.trim();
    if (text) head.push({ role, content: text });
  };
  pushHead("system", input.character.systemPrompt);
  if (input.persona) pushHead("system", `User persona: ${input.persona}`);
  for (const section of cardSections(input.character)) {
    pushHead("system", section);
  }
  const pinned = (input.pinnedFacts ?? []).map((f) => f.trim()).filter(Boolean);
  if (pinned.length > 0) {
    pushHead("system", `Pinned facts about this character:\n- ${pinned.join("\n- ")}`);
  }
  let usedSummary = false;
  const summary = (input.summary ?? "").trim();
  if (summary) {
    pushHead("system", `Conversation so far (summary):\n${summary}`);
    usedSummary = true;
  }
  const retrieved = (input.retrievedFacts ?? []).map((f) => f.trim()).filter(Boolean);
  let usedFactCount = pinned.length;
  if (retrieved.length > 0) {
    pushHead("system", `Recalled facts:\n- ${retrieved.join("\n- ")}`);
    usedFactCount += retrieved.length;
  }
  let headTokens = head.reduce((sum, m) => sum + estimateTokens(m.content), 0);
  const usable = input.history.filter(
    (m) => !("error" in m && m.error) && messageTextOf(m).trim(),
  );
  const tail: DirectChatMessage[] = [];
  let droppedMessages = 0;
  for (let i = usable.length - 1; i >= 0; i -= 1) {
    const text = messageTextOf(usable[i]).trim();
    const cost = estimateTokens(text);
    if (headTokens + cost > budget && tail.length > 0) {
      droppedMessages = i + 1;
      break;
    }
    tail.unshift({ role: usable[i].role, content: text });
    headTokens += cost;
  }
  // Extremely tight budget: keep at least the latest user turn.
  if (tail.length === 0 && usable.length > 0) {
    const last = usable[usable.length - 1];
    tail.push({ role: last.role, content: messageTextOf(last).trim() });
    droppedMessages = usable.length - 1;
  }
  const messages = [...head, ...tail];
  const estimatedTokens = messages.reduce(
    (sum, m) => sum + estimateTokens(m.content),
    0,
  );
  return {
    messages,
    estimatedTokens,
    budget,
    droppedMessages,
    usedSummary,
    usedFactCount,
  };
}
