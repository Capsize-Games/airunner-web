export type LocalProviderKind = "openrouter" | "airunner" | "ollama";

export interface LocalProviderConfig {
  kind: LocalProviderKind;
  baseUrl: string;
  model: string;
  apiKey: string;
  sessionOnlyKey: boolean;
  /** Explicit BYOK opt-in: allow background cloud spend for summaries. */
  autoSummarize?: boolean;
  /** Cheaper override model used for summaries/fact extraction. */
  summarizerModel?: string;
  /** User-editable context window fallback when probing is absent. */
  contextLengthOverride?: number;
  /** Last probed per-model capabilities (cached per provider kind). */
  capabilitiesCache?: ModelCapabilities[];
  capabilitiesUpdatedAt?: string;
  /** Optional local/custom voice server endpoint. */
  voiceEndpoint?: string;
  /** Opt-in semantic memory embedding mode (strictly "none" by default). */
  embeddingsMode?: "none" | "local" | "cloud";
  /** Optional CORS-enabled search endpoint. */
  searchEndpoint?: string;
}

/** Per-model metadata probed from OpenRouter/Ollama/AIRunner. */
export interface ModelCapabilities {
  id: string;
  contextLength?: number;
  supportsVision?: boolean;
  supportsTools?: boolean;
  pricing?: {
    prompt?: number;
    completion?: number;
  };
}

export interface ExampleDialogue {
  user: string;
  assistant: string;
}

export interface ToolPermissions {
  allowNetwork: boolean;
  allowExec: boolean;
  allowMemory: boolean;
  allowImage: boolean;
}

export interface LocalCharacter {
  id: string;
  name: string;
  tagline: string;
  systemPrompt: string;
  greeting: string;
  accent: string;
  temperature: number;
  createdAt: string;
  isStarter?: boolean;
  /** IndexedDB attachments key for the square-cropped avatar Blob. */
  avatarBlobId?: string;
  /** Voice backend voice id (selection UI owned by #19). */
  voiceId?: string;
  exampleDialogues?: ExampleDialogue[];
  lore?: string[];
  toolPermissions?: ToolPermissions;
  updatedAt?: string;
  deletedAt?: string;
}

export interface TextPart {
  kind: "text";
  text: string;
}

export interface ImagePart {
  kind: "image";
  blobId: string;
  mime: string;
  name?: string;
}

export interface FilePart {
  kind: "file";
  blobId: string;
  name: string;
  mime: string;
}

export interface ToolCallPart {
  kind: "tool_call";
  callId: string;
  name: string;
  args: string;
}

export interface ToolResultPart {
  kind: "tool_result";
  callId: string;
  name: string;
  output: string;
  sources?: string[];
  error?: string;
}

export type MessagePart =
  | TextPart
  | ImagePart
  | FilePart
  | ToolCallPart
  | ToolResultPart;

export interface MessageUsage {
  promptTokens?: number;
  completionTokens?: number;
}

export interface LocalMessage {
  id: string;
  role: "user" | "assistant";
  parts: MessagePart[];
  reasoning?: string;
  createdAt: string;
  updatedAt?: string;
  editedAt?: string;
  deletedAt?: string;
  parentId?: string;
  branchId?: string;
  error?: boolean;
  usage?: MessageUsage;
}

/** A v2 message as stored in IndexedDB (carries its owner character). */
export interface StoredMessage extends LocalMessage {
  characterId: string;
}

/** One durable per-character memory fact (never shared across chars). */
export interface MemoryFact {
  id: string;
  characterId: string;
  text: string;
  pinned: boolean;
  createdAt: string;
  updatedAt: string;
}

/** Rolling per-thread summary with provenance for auditability. */
export interface ThreadSummary {
  characterId: string;
  threadKey: string;
  summary: string;
  sourceMessageIds: string[];
  updatedAt: string;
}

export interface UserPersona {
  displayName: string;
  pronouns: string;
  note: string;
}

export type VoiceState = "idle" | "listening" | "thinking" | "speaking";

export interface LocalConsent {
  accepted: boolean;
  acceptedAt: string;
  ageConfirmed18Plus: boolean;
  aiDisclosureConfirmed: boolean;
}

export interface ExportedAttachment {
  id: string;
  name: string;
  mime: string;
  size: number;
  characterId?: string;
  messageId?: string;
  base64: string;
}

export interface LocalWorkspaceBackup {
  schemaVersion: 2;
  exportedAt: string;
  characters: LocalCharacter[];
  threads: Record<string, LocalMessage[]>;
  memories?: MemoryFact[];
  summaries?: ThreadSummary[];
  attachments?: ExportedAttachment[];
  provider?: Omit<LocalProviderConfig, "apiKey"> & { apiKey?: string };
}

export interface DirectProbeResult {
  ok: boolean;
  models: string[];
  message: string;
  capabilities?: ModelCapabilities[];
}

/** Concatenated text of every text part (images/files/tools excluded). */
export function messageText(msg: LocalMessage): string {
  return msg.parts
    .filter((p): p is TextPart => p.kind === "text")
    .map((p) => p.text)
    .join("");
}

/** Build a v2 message holding a single text part. */
export function textMessage(
  id: string,
  role: "user" | "assistant",
  text: string,
  createdAt: string,
): LocalMessage {
  return { id, role, parts: [{ kind: "text", text }], createdAt };
}
