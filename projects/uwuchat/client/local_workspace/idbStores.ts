/**
 * IndexedDB CRUD helpers for `memories`, `summaries`, and `drafts` inside
 * `uwuchat-local`.
 */

import {
  STORE_DRAFTS,
  STORE_MEMORIES,
  STORE_SUMMARIES,
  runTx,
  withDB,
} from "./idb";
import type { MemoryFact, ThreadSummary } from "./types";

export interface DraftRecord {
  characterId: string;
  text: string;
  updatedAt: string;
}

interface StoredSummaryRow extends ThreadSummary {
  id: string;
}

function summaryRowId(characterId: string, threadKey: string): string {
  return `${characterId}::${threadKey}`;
}

function stripSummaryId(row: StoredSummaryRow): ThreadSummary {
  const { id: _omit, ...rest } = row;
  return rest;
}

function runMultiPut<T>(
  storeName: string,
  clearFirst: boolean,
  write: (store: IDBObjectStore) => void,
): Promise<T | void> {
  return withDB(
    (db) =>
      new Promise<void>((resolve, reject) => {
        const tx = db.transaction(storeName, "readwrite");
        const store = tx.objectStore(storeName);
        if (clearFirst) store.clear();
        write(store);
        tx.oncomplete = () => resolve();
        tx.onerror = () => reject(tx.error ?? new Error("tx failed"));
        tx.onabort = () => reject(tx.error ?? new Error("tx aborted"));
      }),
  );
}

export async function listMemoryRecords(): Promise<MemoryFact[]> {
  return withDB((db) =>
    runTx<MemoryFact[]>(db, STORE_MEMORIES, "readonly", (s) => s.getAll()),
  );
}

export async function putMemoryRecord(fact: MemoryFact): Promise<void> {
  await withDB((db) =>
    runTx(db, STORE_MEMORIES, "readwrite", (s) => s.put(fact)),
  );
}

export async function deleteMemoryRecord(id: string): Promise<void> {
  await withDB((db) =>
    runTx(db, STORE_MEMORIES, "readwrite", (s) => s.delete(id)),
  );
}

export async function deleteMemoryRecordsByCharacter(
  characterId: string,
): Promise<void> {
  const all = await listMemoryRecords();
  const ids = all.filter((f) => f.characterId === characterId).map((f) => f.id);
  if (ids.length === 0) return;
  await runMultiPut(STORE_MEMORIES, false, (store) => {
    for (const id of ids) store.delete(id);
  });
}

export async function replaceMemoryRecords(facts: MemoryFact[]): Promise<void> {
  await runMultiPut(STORE_MEMORIES, true, (store) => {
    for (const fact of facts) store.put(fact);
  });
}

export async function listSummaryRecords(): Promise<ThreadSummary[]> {
  const rows = await withDB((db) =>
    runTx<StoredSummaryRow[]>(db, STORE_SUMMARIES, "readonly", (s) => s.getAll()),
  );
  return rows.map(stripSummaryId);
}

export async function putSummaryRecord(entry: ThreadSummary): Promise<void> {
  const row: StoredSummaryRow = {
    ...entry,
    id: summaryRowId(entry.characterId, entry.threadKey),
  };
  await withDB((db) =>
    runTx(db, STORE_SUMMARIES, "readwrite", (s) => s.put(row)),
  );
}

export async function deleteSummaryRecordsByCharacter(
  characterId: string,
): Promise<void> {
  const all = await listSummaryRecords();
  const ids = all
    .filter((s) => s.characterId === characterId)
    .map((s) => summaryRowId(s.characterId, s.threadKey));
  if (ids.length === 0) return;
  await runMultiPut(STORE_SUMMARIES, false, (store) => {
    for (const id of ids) store.delete(id);
  });
}

export async function replaceSummaryRecords(
  entries: ThreadSummary[],
): Promise<void> {
  await runMultiPut(STORE_SUMMARIES, true, (store) => {
    for (const entry of entries) {
      store.put({
        ...entry,
        id: summaryRowId(entry.characterId, entry.threadKey),
      });
    }
  });
}

export async function getDraftRecord(characterId: string): Promise<string> {
  const row = await withDB((db) =>
    runTx<DraftRecord | undefined>(db, STORE_DRAFTS, "readonly", (s) =>
      s.get(characterId),
    ),
  );
  return row?.text ?? "";
}

export async function listDraftRecords(): Promise<DraftRecord[]> {
  return withDB((db) =>
    runTx<DraftRecord[]>(db, STORE_DRAFTS, "readonly", (s) => s.getAll()),
  );
}

export async function putDraftRecord(
  characterId: string,
  text: string,
): Promise<void> {
  if (!text) {
    await deleteDraftRecord(characterId);
    return;
  }
  const row: DraftRecord = {
    characterId,
    text,
    updatedAt: new Date().toISOString(),
  };
  await withDB((db) =>
    runTx(db, STORE_DRAFTS, "readwrite", (s) => s.put(row)),
  );
}

export async function deleteDraftRecord(characterId: string): Promise<void> {
  await withDB((db) =>
    runTx(db, STORE_DRAFTS, "readwrite", (s) => s.delete(characterId)),
  );
}
