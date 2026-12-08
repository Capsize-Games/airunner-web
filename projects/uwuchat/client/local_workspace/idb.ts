/**
 * IndexedDB `uwuchat-local` v1 backing store for `/chat`.
 *
 * Raw IndexedDB API following the `client/src/hooks/conversationsDB.ts`
 * pattern. Stores: `characters`, `messages` (index `byCharacter` on
 * `[characterId, createdAt]`), `threads` (per-character branch metadata),
 * `memories`, `summaries`, `attachments` (Blobs), `drafts`.
 *
 * `localStorage` keeps only small scalars (active character id, consent,
 * persona prefs, non-secret provider settings); everything else lives here.
 */

import type { LocalCharacter, StoredMessage } from "./types";

export const LOCAL_DB_NAME = "uwuchat-local";
export const LOCAL_DB_VERSION = 1;

export const STORE_CHARACTERS = "characters";
export const STORE_MESSAGES = "messages";
export const STORE_THREADS = "threads";
export const STORE_MEMORIES = "memories";
export const STORE_SUMMARIES = "summaries";
export const STORE_ATTACHMENTS = "attachments";
export const STORE_DRAFTS = "drafts";

const INDEX_BY_CHARACTER = "byCharacter";

export interface ThreadMeta {
  characterId: string;
  activeBranchId: string | null;
  updatedAt: string;
}

const openConns = new Set<IDBDatabase>();

export function openLocalDB(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    let req: IDBOpenDBRequest;
    try {
      req = indexedDB.open(LOCAL_DB_NAME, LOCAL_DB_VERSION);
    } catch (err) {
      reject(err instanceof Error ? err : new Error(String(err)));
      return;
    }
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(STORE_CHARACTERS)) {
        db.createObjectStore(STORE_CHARACTERS, { keyPath: "id" });
      }
      if (!db.objectStoreNames.contains(STORE_MESSAGES)) {
        const store = db.createObjectStore(STORE_MESSAGES, {
          keyPath: "id",
        });
        store.createIndex(INDEX_BY_CHARACTER, ["characterId", "createdAt"], {
          unique: false,
        });
      }
      for (const name of [
        STORE_THREADS,
        STORE_MEMORIES,
        STORE_SUMMARIES,
        STORE_ATTACHMENTS,
        STORE_DRAFTS,
      ]) {
        if (!db.objectStoreNames.contains(name)) {
          const keyPath =
            name === STORE_THREADS || name === STORE_DRAFTS
              ? "characterId"
              : "id";
          db.createObjectStore(name, { keyPath });
        }
      }
    };
    req.onsuccess = () => {
      req.result.onversionchange = () => req.result.close();
      resolve(req.result);
    };
    req.onerror = () => reject(req.error ?? new Error("open failed"));
    req.onblocked = () => reject(new Error("database upgrade blocked"));
  });
}

function runTx<T>(
  db: IDBDatabase,
  store: string,
  mode: IDBTransactionMode,
  run: (s: IDBObjectStore) => IDBRequest<T>,
): Promise<T> {
  return new Promise((resolve, reject) => {
    const tx = db.transaction(store, mode);
    let value: T | undefined;
    let failed: unknown;
    tx.oncomplete = () => {
      if (failed !== undefined) {
        reject(failed instanceof Error ? failed : new Error(String(failed)));
      } else {
        resolve(value as T);
      }
    };
    tx.onerror = () => reject(tx.error ?? new Error("tx failed"));
    tx.onabort = () => reject(tx.error ?? new Error("tx aborted"));
    try {
      const req = run(tx.objectStore(store));
      req.onsuccess = () => {
        value = req.result;
      };
      req.onerror = () => {
        failed = req.error;
      };
    } catch (err) {
      failed = err;
      try {
        tx.abort();
      } catch {
        // Ignore abort failures; onabort reports the error.
      }
    }
  });
}

async function withDB<T>(fn: (db: IDBDatabase) => Promise<T>): Promise<T> {
  const db = await openLocalDB();
  openConns.add(db);
  try {
    return await fn(db);
  } finally {
    openConns.delete(db);
    db.close();
  }
}

export async function putRecord(
  store: string,
  value: unknown,
): Promise<void> {
  await withDB((db) => runTx(db, store, "readwrite", (s) => s.put(value)));
}

export async function getRecord<T>(
  store: string,
  key: string,
): Promise<T | null> {
  const out = await withDB((db) =>
    runTx<T | undefined>(db, store, "readonly", (s) => s.get(key)),
  );
  return out ?? null;
}

export async function getAllRecords<T>(store: string): Promise<T[]> {
  return withDB((db) =>
    runTx<T[]>(db, store, "readonly", (s) => s.getAll()),
  );
}

export async function deleteRecord(
  store: string,
  key: string,
): Promise<void> {
  await withDB((db) =>
    runTx(db, store, "readwrite", (s) => s.delete(key)),
  );
}

export async function listMessages(
  characterId: string,
): Promise<StoredMessage[]> {
  return withDB((db) =>
    new Promise<StoredMessage[]>((resolve, reject) => {
      const tx = db.transaction(STORE_MESSAGES, "readonly");
      const index = tx.objectStore(STORE_MESSAGES).index(INDEX_BY_CHARACTER);
      const range = IDBKeyRange.bound(
        [characterId, ""],
        [characterId, "￿"],
      );
      const req = index.getAll(range);
      req.onsuccess = () => resolve((req.result as StoredMessage[]) ?? []);
      req.onerror = () => reject(req.error ?? new Error("query failed"));
      tx.onerror = () => reject(tx.error ?? new Error("tx failed"));
    }),
  );
}

function attemptDelete(): Promise<void> {
  return new Promise<void>((resolve, reject) => {
    let req: IDBOpenDBRequest;
    try {
      req = indexedDB.deleteDatabase(LOCAL_DB_NAME);
    } catch (err) {
      reject(err instanceof Error ? err : new Error(String(err)));
      return;
    }
    req.onsuccess = () => resolve();
    req.onerror = () => reject(req.error ?? new Error("delete failed"));
    req.onblocked = () => reject(new Error("delete blocked by open tab"));
  });
}

export async function deleteLocalDatabase(): Promise<void> {
  for (const db of openConns) {
    try {
      db.close();
    } catch {
      // Ignore close failures; the delete attempt reports the outcome.
    }
  }
  openConns.clear();
  try {
    await attemptDelete();
  } catch (err) {
    if (err instanceof Error && err.message.includes("blocked")) {
      await new Promise((r) => setTimeout(r, 0));
      await attemptDelete();
    } else {
      throw err;
    }
  }
}

export async function estimateLocalBytes(): Promise<{
  bytes: number;
  characterCount: number;
  messageCount: number;
}> {
  const [characters, messages] = await Promise.all([
    getAllRecords<LocalCharacter>(STORE_CHARACTERS),
    getAllRecords<StoredMessage>(STORE_MESSAGES),
  ]);
  let bytes = 0;
  for (const c of characters) bytes += JSON.stringify(c).length * 2;
  for (const m of messages) bytes += JSON.stringify(m).length * 2;
  const visible = messages.filter((m) => !m.deletedAt).length;
  return {
    bytes,
    characterCount: characters.length,
    messageCount: visible,
  };
}
