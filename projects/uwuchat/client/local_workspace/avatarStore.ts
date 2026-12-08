import { blobToBytes } from "./avatarImage";
import { newLocalId } from "./memory";

export {
  AVATAR_MAX_PX,
  canProcessImages,
  cropSquareResize,
  sniffImageKind,
  validateAvatarFile,
  type AvatarRejection,
} from "./avatarImage";

const DB_NAME = "uwuchat-local-media";
const STORE = "attachments";

function openDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, 1);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(STORE)) {
        db.createObjectStore(STORE, { keyPath: "id" });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error ?? new Error("IDB open failed."));
  });
}

function tx<T>(
  mode: IDBTransactionMode,
  run: (s: IDBObjectStore) => IDBRequest<T>,
): Promise<T> {
  return openDb().then(
    (db) =>
      new Promise<T>((resolve, reject) => {
        const t = db.transaction(STORE, mode);
        let settled = false;
        let result: T;
        let hasResult = false;
        const closeDb = () => {
          try {
            db.close();
          } catch {
            // Ignore close errors.
          }
        };
        const fail = (err: unknown) => {
          if (settled) return;
          settled = true;
          closeDb();
          reject(err instanceof Error ? err : new Error("IDB failed."));
        };
        const req = run(t.objectStore(STORE));
        req.onsuccess = () => {
          result = req.result;
          hasResult = true;
        };
        req.onerror = () => fail(req.error);
        t.oncomplete = () => {
          closeDb();
          if (!settled) {
            settled = true;
            resolve(hasResult ? result : (undefined as T));
          }
        };
        t.onerror = () => fail(t.error ?? new Error("IDB tx failed."));
        t.onabort = () => fail(t.error ?? new Error("IDB tx aborted."));
      }),
  );
}

export async function saveAvatarBlob(
  blobOrResized: Blob | { blob: Blob; mime: string },
  mime?: string,
): Promise<string> {
  const actualBlob =
    blobOrResized instanceof Blob ? blobOrResized : blobOrResized.blob;
  const actualMime =
    blobOrResized instanceof Blob
      ? actualBlob.type || mime || "image/png"
      : blobOrResized.mime || actualBlob.type || mime || "image/webp";
  const id = newLocalId("avatar");
  const bytes = await blobToBytes(actualBlob);
  await tx("readwrite", (s) =>
    s.put({
      id,
      bytes,
      mime: actualMime,
      createdAt: new Date().toISOString(),
    }),
  );
  return id;
}

function isByteBuffer(value: unknown): value is ArrayBuffer {
  return (
    !!value &&
    typeof value === "object" &&
    typeof (value as { byteLength?: unknown }).byteLength === "number"
  );
}

export async function loadAvatarBlob(id: string): Promise<Blob | null> {
  const rec = await tx("readonly", (s) => s.get(id));
  const record = rec as { bytes?: unknown; mime?: string } | undefined;
  if (!record || !isByteBuffer(record.bytes)) return null;
  try {
    return new Blob([record.bytes], { type: record.mime ?? "" });
  } catch {
    return null;
  }
}

export async function deleteAvatarBlob(id: string): Promise<void> {
  await tx("readwrite", (s) => s.delete(id));
}

export async function deleteAvatarDatabase(): Promise<void> {
  await new Promise<void>((resolve) => {
    try {
      const req = indexedDB.deleteDatabase(DB_NAME);
      req.onsuccess = () => resolve();
      req.onerror = () => resolve();
      req.onblocked = () => resolve();
    } catch {
      resolve();
    }
  });
}

const urlCache = new Map<string, string>();

export async function getAvatarObjectUrl(id: string): Promise<string | null> {
  const cached = urlCache.get(id);
  if (cached) return cached;
  const blob = await loadAvatarBlob(id);
  if (!blob) return null;
  const url = URL.createObjectURL(blob);
  urlCache.set(id, url);
  return url;
}

export function revokeAvatarUrl(id: string): void {
  const url = urlCache.get(id);
  if (url) {
    try {
      URL.revokeObjectURL(url);
    } catch {
      // Ignore revoke failures in non-DOM/mocked environments.
    }
    urlCache.delete(id);
  }
}

export function revokeAllAvatarUrls(): void {
  for (const id of [...urlCache.keys()]) revokeAvatarUrl(id);
}
