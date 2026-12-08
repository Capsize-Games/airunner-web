export type LocalProviderKind = "openrouter" | "airunner" | "ollama";

export interface LocalProviderConfig {
  kind: LocalProviderKind;
  baseUrl: string;
  model: string;
  apiKey: string;
  sessionOnlyKey: boolean;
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
  voiceId?: string;
  avatarBlobId?: string;
}

export type MessagePart =
  | { kind: "text"; text: string }
  | { kind: "image"; blobId: string; mime: string; name?: string }
  | { kind: "file"; blobId: string; name: string; mime: string };

export interface LocalMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  createdAt: string;
  error?: boolean;
  reasoning?: string;
  parts?: MessagePart[];
  updatedAt?: string;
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

export interface LocalWorkspaceBackup {
  schemaVersion: 1;
  exportedAt: string;
  characters: LocalCharacter[];
  threads: Record<string, LocalMessage[]>;
  provider?: Omit<LocalProviderConfig, "apiKey"> & { apiKey?: string };
}

export interface DirectProbeResult {
  ok: boolean;
  models: string[];
  message: string;
}
