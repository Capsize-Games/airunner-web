import {
  STORE_CHARACTERS,
  STORE_MEMORIES,
  STORE_MESSAGES,
  STORE_SUMMARIES,
  STORE_THREADS,
  type ThreadMeta,
  getAllRecords,
  localDbExists,
  withDB,
} from "./idb";
import { listAttachmentBlobs } from "./idbAttachments";
import type {
  LocalCharacter,
  LocalMessage,
  MemoryFact,
  StoredMessage,
  ThreadSummary,
} from "./types";

function pruneAndPut(
  store: IDBObjectStore,
  keepKeys: Set<string>,
  records: unknown[],
  onFail: (err: unknown) => void,
): void {
  const req = store.getAllKeys();
  req.onsuccess = () => {
    try {
      for (const rawKey of req.result ?? []) {
        if (!keepKeys.has(String(rawKey))) store.delete(rawKey);
      }
      for (const rec of records) store.put(rec);
    } catch (err) {
      onFail(err);
    }
  };
  req.onerror = () => onFail(req.error ?? new Error("key scan failed"));
}

export async function saveWorkspaceAtomic(
  characters: LocalCharacter[],
  threads: Record<string, LocalMessage[]>,
  branches: Record<string, string | null>,
): Promise<void> {
  const charIds = new Set(characters.map((c) => c.id));
  const msgIds = new Set<string>();
  const storedMsgs: StoredMessage[] = [];
  for (const [charId, list] of Object.entries(threads)) {
    for (const m of list) {
      msgIds.add(m.id);
      storedMsgs.push({ ...m, characterId: charId });
    }
  }
  const branchKeep = new Set<string>([...charIds, ...Object.keys(branches)]);
  const now = new Date().toISOString();
  const metas: ThreadMeta[] = Object.entries(branches).map(
    ([characterId, activeBranchId]) => ({
      characterId,
      activeBranchId,
      updatedAt: now,
    }),
  );

  await withDB(
    (db) =>
      new Promise<void>((resolve, reject) => {
        const tx = db.transaction(
          [STORE_CHARACTERS, STORE_MESSAGES, STORE_THREADS],
          "readwrite",
        );
        let settled = false;
        const fail = (err: unknown) => {
          if (settled) return;
          settled = true;
          try {
            tx.abort();
          } catch {
            // Ignore abort errors; reject reports the cause.
          }
          reject(err instanceof Error ? err : new Error(String(err)));
        };
        tx.oncomplete = () => {
          if (!settled) {
            settled = true;
            resolve();
          }
        };
        tx.onerror = () => fail(tx.error ?? new Error("tx failed"));
        tx.onabort = () => fail(tx.error ?? new Error("tx aborted"));

        pruneAndPut(tx.objectStore(STORE_CHARACTERS), charIds, characters, fail);
        pruneAndPut(tx.objectStore(STORE_MESSAGES), msgIds, storedMsgs, fail);
        pruneAndPut(tx.objectStore(STORE_THREADS), branchKeep, metas, fail);
      }),
  );
}

export async function estimateLocalBytes(): Promise<{
  bytes: number;
  characterCount: number;
  messageCount: number;
}> {
  if ((await localDbExists()) === false) {
    return { bytes: 0, characterCount: 0, messageCount: 0 };
  }
  const [characters, messages, memories, summaries, attachments] =
    await Promise.all([
      getAllRecords<LocalCharacter>(STORE_CHARACTERS),
      getAllRecords<StoredMessage>(STORE_MESSAGES),
      getAllRecords<MemoryFact>(STORE_MEMORIES),
      getAllRecords<ThreadSummary>(STORE_SUMMARIES),
      listAttachmentBlobs(),
    ]);
  let bytes = 0;
  for (const c of characters) bytes += JSON.stringify(c).length * 2;
  for (const m of messages) bytes += JSON.stringify(m).length * 2;
  for (const f of memories) bytes += JSON.stringify(f).length * 2;
  for (const s of summaries) bytes += JSON.stringify(s).length * 2;
  for (const a of attachments) bytes += a.size || a.blob.size;
  const visible = messages.filter((m) => !m.deletedAt).length;
  return {
    bytes,
    characterCount: characters.length,
    messageCount: visible,
  };
}
