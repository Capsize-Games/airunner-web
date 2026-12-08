import type { MessagePart, MessageUsage, ToolPermissions } from "./types";

export interface SyncRecord {
  id: string;
  updatedAt?: string;
  deletedAt?: string | null;
}

export interface SyncCharacter extends SyncRecord {
  name: string;
  tagline?: string;
  systemPrompt?: string;
  greeting?: string;
  accent?: string;
  temperature?: number;
  createdAt?: string;
  isStarter?: boolean;
  avatarBlobId?: string;
  voiceId?: string;
  exampleDialogues?: Array<{ user: string; assistant: string }>;
  lore?: string[];
  toolPermissions?: ToolPermissions | Record<string, boolean>;
}

export interface SyncMessage extends SyncRecord {
  role: string;
  content?: string;
  parts?: MessagePart[];
  reasoning?: string;
  createdAt?: string;
  editedAt?: string;
  parentId?: string;
  branchId?: string;
  error?: boolean;
  usage?: MessageUsage;
}

export interface SyncMemory extends SyncRecord {
  characterId: string;
  text: string;
  pinned?: boolean;
  createdAt?: string;
}

export interface SyncSummary {
  id?: string;
  characterId: string;
  threadKey: string;
  summary: string;
  sourceMessageIds?: string[];
  updatedAt?: string;
  deletedAt?: string | null;
}

export interface SyncBundle {
  format: string;
  schemaVersion: number;
  exportedAt: string;
  revision: string;
  characters: SyncCharacter[];
  threads: Record<string, SyncMessage[]>;
  memories?: SyncMemory[];
  summaries?: SyncSummary[];
  tombstones?: SyncRecord[];
}

export interface MergeResult {
  characters: SyncCharacter[];
  threads: Record<string, SyncMessage[]>;
  memories: SyncMemory[];
  summaries: SyncSummary[];
  conflicts: SyncCharacter[];
  tombstones: SyncRecord[];
  applied: number;
  skipped: number;
}
