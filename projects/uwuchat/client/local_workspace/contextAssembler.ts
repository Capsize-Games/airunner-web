import type { DirectChatMessage } from "./directChatHttp";
import { FALLBACK_CONTEXT_LENGTH, resolveContextBudget } from "./modelCapabilities";
import { messageText } from "./types";
import type { LocalCharacter, LocalMessage, ModelCapabilities } from "./types";

/** Conservative fixed budgets so media/tool content cannot blow the window. */
export const IMAGE_PART_TOKENS = 1024;
export const TOOL_OUTPUT_MAX_CHARS = 2000;
export const DEFAULT_CHARS_PER_TOKEN = 4;

export function estimateTokens(
  text: string,
  charsPerToken = DEFAULT_CHARS_PER_TOKEN,
): number {
  if (!text) return 0;
  const rate =
    Number.isFinite(charsPerToken) && charsPerToken > 0
      ? charsPerToken
      : DEFAULT_CHARS_PER_TOKEN;
  return Math.max(1, Math.ceil(text.length / rate));
}

/** Calibrate chars/token from observed provider promptTokens usage. */
export function calibrateCharsPerToken(
  estimatedChars: number,
  actualPromptTokens: number,
): number {
  if (
    !Number.isFinite(estimatedChars) ||
    !Number.isFinite(actualPromptTokens) ||
    estimatedChars <= 0 ||
    actualPromptTokens <= 0
  ) {
    return DEFAULT_CHARS_PER_TOKEN;
  }
  return Math.min(8, Math.max(1.5, estimatedChars / actualPromptTokens));
}

export function truncateToolOutput(output: string): string {
  if (output.length <= TOOL_OUTPUT_MAX_CHARS) return output;
  return `${output.slice(0, TOOL_OUTPUT_MAX_CHARS)}…[truncated]`;
}

type ReadableMessage = LocalMessage & {
  parts?: ReadonlyArray<{
    kind?: unknown;
    text?: unknown;
    output?: unknown;
  }>;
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

/** Token cost of one message, charging `IMAGE_PART_TOKENS` per image part. */
export function estimateMessageTokens(
  msg: LocalMessage,
  charsPerToken = DEFAULT_CHARS_PER_TOKEN,
): number {
  const v2 = msg as ReadableMessage;
  if (!Array.isArray(v2.parts)) {
    return estimateTokens(messageText(msg), charsPerToken);
  }
  let total = 0;
  for (const part of v2.parts) {
    if (!part || typeof part !== "object") continue;
    if (part.kind === "image") {
      total += IMAGE_PART_TOKENS;
    } else if (part.kind === "text" && typeof part.text === "string") {
      total += estimateTokens(part.text, charsPerToken);
    } else if (part.kind === "tool_result" && typeof part.output === "string") {
      total += estimateTokens(truncateToolOutput(part.output), charsPerToken);
    }
  }
  return total;
}

export function cosineSimilarity(
  a: readonly number[],
  b: readonly number[],
): number {
  const len = Math.min(a.length, b.length);
  if (len === 0) return 0;
  let dot = 0;
  let normA = 0;
  let normB = 0;
  for (let i = 0; i < len; i += 1) {
    dot += a[i] * b[i];
    normA += a[i] * a[i];
    normB += b[i] * b[i];
  }
  const denom = Math.sqrt(normA) * Math.sqrt(normB);
  return denom > 0 ? dot / denom : 0;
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
  charsPerToken?: number;
}

export interface AssembledContext {
  messages: DirectChatMessage[];
  estimatedTokens: number;
  budget: number;
  droppedMessages: number;
  usedSummary: boolean;
  usedFactCount: number;
}

interface HeadSection {
  key: "system" | "persona" | "examples" | "lore" | "pinned" | "summary" | "retrieved";
  dropOrder: number;
  content: string;
}

function buildHeadSections(input: ContextInput): {
  sections: HeadSection[];
  pinnedCount: number;
  retrievedCount: number;
} {
  const sections: HeadSection[] = [];
  const push = (
    key: HeadSection["key"],
    dropOrder: number,
    content: string,
  ) => {
    const trimmed = content.trim();
    if (trimmed) sections.push({ key, dropOrder, content: trimmed });
  };
  push("system", 99, input.character.systemPrompt);
  if (input.persona) push("persona", 98, `User persona: ${input.persona}`);
  const dialogues = input.character.exampleDialogues ?? [];
  if (dialogues.length > 0) {
    const lines = dialogues
      .slice(0, 6)
      .map((d) => `User: ${d.user}\n${input.character.name}: ${d.assistant}`);
    push("examples", 2, `Example dialogue:\n${lines.join("\n---\n")}`);
  }
  const lore = input.character.lore ?? [];
  if (lore.length > 0) {
    push("lore", 1, `Lore:\n${lore.slice(0, 12).join("\n")}`);
  }
  const pinned = (input.pinnedFacts ?? []).map((f) => f.trim()).filter(Boolean);
  if (pinned.length > 0) {
    push("pinned", 97, `Pinned facts about this character:\n- ${pinned.join("\n- ")}`);
  }
  const summary = (input.summary ?? "").trim();
  if (summary) {
    push("summary", 4, `Conversation so far (summary):\n${summary}`);
  }
  const retrieved = (input.retrievedFacts ?? []).map((f) => f.trim()).filter(Boolean);
  if (retrieved.length > 0) {
    push("retrieved", 3, `Recalled facts:\n- ${retrieved.join("\n- ")}`);
  }
  return { sections, pinnedCount: pinned.length, retrievedCount: retrieved.length };
}

function trimHeadToBudget(
  sections: HeadSection[],
  budget: number,
  rate: number,
): HeadSection[] {
  let kept = [...sections];
  const tokensOf = (list: HeadSection[]) =>
    list.reduce((sum, s) => sum + estimateTokens(s.content, rate), 0);
  for (const dropOrder of [1, 2, 3, 4]) {
    if (tokensOf(kept) <= budget) break;
    kept = kept.filter((s) => s.dropOrder !== dropOrder);
  }
  return kept;
}

export function assembleContext(input: ContextInput): AssembledContext {
  const rate = input.charsPerToken ?? DEFAULT_CHARS_PER_TOKEN;
  const budget = resolveContextBudget({
    capabilities: input.capabilities,
    modelId: input.modelId,
    override: input.contextOverride,
    fallback: input.contextLength ?? FALLBACK_CONTEXT_LENGTH,
  });
  const built = buildHeadSections(input);
  const keptHead = trimHeadToBudget(built.sections, budget, rate);
  const head: DirectChatMessage[] = keptHead.map((s) => ({
    role: "system",
    content: s.content,
  }));
  const usedSummary = keptHead.some((s) => s.key === "summary");
  const usedFactCount =
    (keptHead.some((s) => s.key === "pinned") ? built.pinnedCount : 0) +
    (keptHead.some((s) => s.key === "retrieved") ? built.retrievedCount : 0);

  let usedTokens = head.reduce((sum, m) => sum + estimateTokens(m.content, rate), 0);
  const usable = input.history.filter(
    (m) => !m.deletedAt && !("error" in m && m.error) && messageTextOf(m).trim(),
  );
  const tail: DirectChatMessage[] = [];
  let droppedMessages = 0;
  for (let i = usable.length - 1; i >= 0; i -= 1) {
    const text = messageTextOf(usable[i]).trim();
    const cost = estimateMessageTokens(usable[i], rate);
    if (usedTokens + cost > budget && tail.length > 0) {
      droppedMessages = i + 1;
      break;
    }
    tail.unshift({ role: usable[i].role, content: text });
    usedTokens += cost;
  }
  if (tail.length === 0 && usable.length > 0) {
    const last = usable[usable.length - 1];
    tail.push({ role: last.role, content: messageTextOf(last).trim() });
    usedTokens += estimateMessageTokens(last, rate);
    droppedMessages = usable.length - 1;
  }
  return {
    messages: [...head, ...tail],
    estimatedTokens: usedTokens,
    budget,
    droppedMessages,
    usedSummary,
    usedFactCount,
  };
}
