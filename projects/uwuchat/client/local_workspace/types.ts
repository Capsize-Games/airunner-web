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
  browserTools: boolean;
  codeExecution: boolean;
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

export interface LocalMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  createdAt: string;
  error?: boolean;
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

export interface LocalConsent {
  accepted: boolean;
  acceptedAt: string;
  ageConfirmed18Plus: boolean;
  aiDisclosureConfirmed: boolean;
}

export interface LocalWorkspaceBackup {
  schemaVersion: 1;
  exportedAt: string;
  characters: LocalCharacter[];
  threads: Record<string, LocalMessage[]>;
  memories?: MemoryFact[];
  summaries?: ThreadSummary[];
  provider?: Omit<LocalProviderConfig, "apiKey"> & { apiKey?: string };
}

export interface DirectProbeResult {
  ok: boolean;
  models: string[];
  message: string;
  capabilities?: ModelCapabilities[];
}
