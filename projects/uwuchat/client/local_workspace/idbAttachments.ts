/**
 * IndexedDB `attachments` store helpers for `/chat` (`uwuchat-local`).
 * Stores binary payloads as ArrayBuffer + metadata for WebKit/jsdom safety
 * and reconstructs `Blob` instances on read.
 */

import { STORE_ATTACHMENTS, runTx, withDB } from "./idb";

export interface AttachmentMeta {
  name: string;
  mime: string;
  size: number;
  characterId?: string;
  messageId?: string;
}

export interface AttachmentBlobRecord extends AttachmentMeta {
  id: string;
  blob: Blob;
}

interface StoredAttachmentRow extends AttachmentMeta {
  id: string;
  bytes?: ArrayBuffer;
  blob?: Blob;
  updatedAt: string;
}

/** Read Blob bytes with FileReader fallback for older WebKit / jsdom. */
export async function blobToBytes(blob: Blob): Promise<ArrayBuffer> {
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

/** Encode bytes as base64 in chunks to avoid call-stack limits. */
export function bytesToBase64(bytes: Uint8Array): string {
  const chunk = 0x8000;
  let binary = "";
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunk));
  }
  return btoa(binary);
}

function hydrateAttachment(row: StoredAttachmentRow): AttachmentBlobRecord | null {
  const mime = row.mime || "application/octet-stream";
  let blob: Blob | null = null;
  if (row.bytes && typeof row.bytes.byteLength === "number") {
    blob = new Blob([row.bytes], { type: mime });
  } else if (row.blob instanceof Blob) {
    blob = row.blob;
  }
  if (!blob) return null;
  return {
    id: row.id,
    blob,
    name: row.name,
    mime,
    size: row.size ?? blob.size,
    characterId: row.characterId,
    messageId: row.messageId,
  };
}

export async function saveAttachmentBlob(
  id: string,
  blob: Blob,
  meta: AttachmentMeta,
): Promise<void> {
  const bytes = await blobToBytes(blob);
  const row: StoredAttachmentRow = {
    id,
    bytes,
    name: meta.name,
    mime: meta.mime,
    size: meta.size,
    characterId: meta.characterId,
    messageId: meta.messageId,
    updatedAt: new Date().toISOString(),
  };
  await withDB((db) => runTx(db, STORE_ATTACHMENTS, "readwrite", (s) => s.put(row)));
}

export async function loadAttachmentBlob(
  id: string,
): Promise<AttachmentBlobRecord | null> {
  const row = await withDB((db) =>
    runTx<StoredAttachmentRow | undefined>(
      db,
      STORE_ATTACHMENTS,
      "readonly",
      (s) => s.get(id),
    ),
  );
  return row ? hydrateAttachment(row) : null;
}

export async function deleteAttachmentBlob(id: string): Promise<void> {
  await withDB((db) =>
    runTx(db, STORE_ATTACHMENTS, "readwrite", (s) => s.delete(id)),
  );
}

export async function listAttachmentBlobs(): Promise<AttachmentBlobRecord[]> {
  const rows = await withDB((db) =>
    runTx<StoredAttachmentRow[]>(db, STORE_ATTACHMENTS, "readonly", (s) =>
      s.getAll(),
    ),
  );
  return rows
    .map(hydrateAttachment)
    .filter((item): item is AttachmentBlobRecord => item !== null);
}
