import { newLocalId } from "./memory";

const DB_NAME = "uwuchat-local-media";
const STORE = "attachments";
export const AVATAR_MAX_PX = 256;

const ALLOWED_MIME = new Set(["image/jpeg", "image/png", "image/webp"]);

export function canProcessImages(): boolean {
  return (
    typeof createImageBitmap === "function" &&
    typeof document !== "undefined" &&
    typeof document.createElement === "function"
  );
}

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

function tx<T>(mode: IDBTransactionMode, run: (s: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  return openDb().then(
    (db) =>
      new Promise<T>((resolve, reject) => {
        const t = db.transaction(STORE, mode);
        const req = run(t.objectStore(STORE));
        req.onsuccess = () => resolve(req.result);
        req.onerror = () => reject(req.error ?? new Error("IDB failed."));
        t.oncomplete = () => db.close();
      }),
  );
}

export async function saveAvatarBlob(blob: Blob, mime: string): Promise<string> {
  const id = newLocalId("avatar");
  const bytes = await blobToBytes(blob);
  await tx("readwrite", (s) =>
    s.put({ id, bytes, mime, createdAt: new Date().toISOString() }),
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

function headerOf(bytes: Uint8Array): string {
  return Array.from(bytes.slice(0, 12))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join(" ");
}

export function sniffImageKind(bytes: Uint8Array): "jpeg" | "png" | "webp" | null {
  if (bytes.length >= 3 && bytes[0] === 0xff && bytes[1] === 0xd8 && bytes[2] === 0xff) {
    return "jpeg";
  }
  if (
    bytes.length >= 8 &&
    bytes[0] === 0x89 && bytes[1] === 0x50 && bytes[2] === 0x4e &&
    bytes[3] === 0x47 && bytes[4] === 0x0d && bytes[5] === 0x0a &&
    bytes[6] === 0x1a && bytes[7] === 0x0a
  ) {
    return "png";
  }
  if (
    bytes.length >= 12 &&
    bytes[0] === 0x52 && bytes[1] === 0x49 && bytes[2] === 0x46 &&
    bytes[3] === 0x46 && bytes[8] === 0x57 && bytes[9] === 0x45 &&
    bytes[10] === 0x42 && bytes[11] === 0x50
  ) {
    return "webp";
  }
  return null;
}

export type AvatarRejection =
  | "too_large"
  | "bad_type"
  | "bad_bytes"
  | "blocked_svg_html";

/** Blob read that works without Blob.arrayBuffer (older tablets, jsdom). */
async function blobToBytes(blob: Blob): Promise<ArrayBuffer> {
  if (typeof blob.arrayBuffer === "function") {
    return blob.arrayBuffer();
  }
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result as ArrayBuffer);
    reader.onerror = () => reject(reader.error ?? new Error("Read failed."));
    reader.readAsArrayBuffer(blob);
  });
}

/** Header read that works without Blob.arrayBuffer (older tablets, jsdom). */
async function readHeadBytes(file: Blob): Promise<Uint8Array> {
  return new Uint8Array(await blobToBytes(file.slice(0, 12)));
}

export async function validateAvatarFile(
  file: File,
  maxBytes = 8 * 1024 * 1024,
): Promise<{ blob?: Blob; mime?: string; error?: AvatarRejection }> {
  if (file.size > maxBytes) return { error: "too_large" };
  const name = file.name.toLowerCase();
  if (name.endsWith(".svg") || name.endsWith(".html") || name.endsWith(".htm")) {
    return { error: "blocked_svg_html" };
  }
  if (file.type && !ALLOWED_MIME.has(file.type)) {
    if (file.type.includes("svg") || file.type.includes("html")) {
      return { error: "blocked_svg_html" };
    }
    return { error: "bad_type" };
  }
  const head = await readHeadBytes(file);
  const kind = sniffImageKind(head);
  if (!kind) {
    const text = new TextDecoder().decode(head).toLowerCase();
    if (text.includes("<svg") || text.includes("<html")) {
      return { error: "blocked_svg_html" };
    }
    void headerOf(head);
    return { error: "bad_bytes" };
  }
  return { blob: file, mime: `image/${kind === "jpeg" ? "jpeg" : kind}` };
}

/** Center square-crop + downscale to a size-capped PNG/WebP Blob. */
export async function cropSquareResize(blob: Blob, maxPx = AVATAR_MAX_PX): Promise<Blob> {
  const bitmap = await createImageBitmap(blob);
  try {
    const side = Math.min(bitmap.width, bitmap.height);
    const sx = Math.floor((bitmap.width - side) / 2);
    const sy = Math.floor((bitmap.height - side) / 2);
    const scale = Math.min(1, maxPx / side);
    const out = Math.max(1, Math.round(side * scale));
    const canvas = document.createElement("canvas");
    canvas.width = out;
    canvas.height = out;
    const ctx = canvas.getContext("2d");
    if (!ctx) return blob;
    ctx.drawImage(bitmap, sx, sy, side, side, 0, 0, out, out);
    const outBlob = await new Promise<Blob | null>((resolve) => {
      canvas.toBlob(resolve, "image/webp", 0.85);
    });
    return outBlob ?? blob;
  } finally {
    bitmap.close();
  }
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
    URL.revokeObjectURL(url);
    urlCache.delete(id);
  }
}

export function revokeAllAvatarUrls(): void {
  for (const id of [...urlCache.keys()]) revokeAvatarUrl(id);
}
