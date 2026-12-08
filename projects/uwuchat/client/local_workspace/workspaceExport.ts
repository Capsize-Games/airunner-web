import { STARTER_CHARACTERS } from "./defaults";
import { listAttachmentBlobs, localDbExists } from "./idb";
import { blobToBytes, bytesToBase64 } from "./idbAttachments";
import { loadAllFacts, loadAllSummaries } from "./memory";
import { loadStoredProvider } from "./storage";
import type {
  ExportedAttachment,
  LocalCharacter,
  LocalMessage,
  LocalWorkspaceBackup,
} from "./types";
import { loadWorkspaceFromIDB } from "./workspaceStore";

export async function estimateAttachmentsBytes(): Promise<number> {
  if ((await localDbExists()) === false) return 0;
  try {
    const items = await listAttachmentBlobs();
    return items.reduce((sum, item) => sum + (item.size || item.blob.size), 0);
  } catch {
    return 0;
  }
}

export async function exportBrowserWorkspaceJson(
  includeApiKey = false,
  includeImages = false,
): Promise<string> {
  let characters: LocalCharacter[] = STARTER_CHARACTERS;
  let threads: Record<string, LocalMessage[]> = {};
  if ((await localDbExists()) !== false) {
    try {
      const loaded = await loadWorkspaceFromIDB();
      characters = loaded.characters;
      threads = loaded.threads;
    } catch {
      // Fall back to starters when IndexedDB is unavailable.
    }
  }
  const [memories, summaries] = await Promise.all([
    loadAllFacts(),
    loadAllSummaries(),
  ]);
  let attachments: ExportedAttachment[] | undefined;
  if (includeImages && (await localDbExists()) !== false) {
    const blobs = await listAttachmentBlobs();
    attachments = await Promise.all(
      blobs.map(async (item) => ({
        id: item.id,
        name: item.name,
        mime: item.mime,
        size: item.size,
        characterId: item.characterId,
        messageId: item.messageId,
        base64: bytesToBase64(new Uint8Array(await blobToBytes(item.blob))),
      })),
    );
  }
  const provider = loadStoredProvider();
  const payload: LocalWorkspaceBackup = {
    schemaVersion: 2,
    exportedAt: new Date().toISOString(),
    characters,
    threads,
    memories,
    summaries,
    ...(attachments && attachments.length > 0 ? { attachments } : {}),
    provider: includeApiKey ? provider : { ...provider, apiKey: undefined },
  };
  return JSON.stringify(payload, null, 2);
}

export async function estimateQuota(): Promise<{
  quota?: number;
  usage?: number;
} | null> {
  try {
    const estimate = await navigator.storage?.estimate?.();
    if (!estimate) return null;
    return { quota: estimate.quota, usage: estimate.usage };
  } catch {
    return null;
  }
}
