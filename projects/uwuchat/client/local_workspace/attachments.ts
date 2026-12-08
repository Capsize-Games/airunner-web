export const ATTACH_MAX_BYTES = 8_000_000;
export const ATTACH_MAX_COUNT = 6;
const ALLOWED_IMAGE = new Set(["image/png", "image/jpeg", "image/webp"]);

export interface ValidatedAttachment {
  blob: Blob;
  name: string;
  mime: string;
  kind: "image" | "file";
  blobId: string;
}

export function safeAttachmentName(raw: string): string {
  const base = raw.split(/[\\/]/).pop() ?? "file";
  const cleaned = base.replace(/[^a-zA-Z0-9._-]+/g, "_").slice(0, 96);
  return cleaned || "file";
}

export function detectMimeFromMagic(bytes: Uint8Array): string | null {
  if (
    bytes.length >= 8 &&
    bytes[0] === 0x89 &&
    bytes[1] === 0x50 &&
    bytes[2] === 0x4e &&
    bytes[3] === 0x47
  ) {
    return "image/png";
  }
  if (bytes.length >= 3 && bytes[0] === 0xff && bytes[1] === 0xd8) {
    return "image/jpeg";
  }
  if (
    bytes.length >= 12 &&
    bytes[0] === 0x52 &&
    bytes[1] === 0x49 &&
    bytes[2] === 0x46 &&
    bytes[3] === 0x46 &&
    bytes[8] === 0x57 &&
    bytes[9] === 0x45 &&
    bytes[10] === 0x42 &&
    bytes[11] === 0x50
  ) {
    return "image/webp";
  }
  return null;
}

export function isBlockedAttachment(mime: string, name: string): boolean {
  const lower = `${mime.toLowerCase()} ${name.toLowerCase()}`;
  if (lower.includes("svg") || lower.includes("html")) return true;
  if (mime.startsWith("image/") && !ALLOWED_IMAGE.has(mime)) return true;
  return false;
}

async function readHeadBytes(blob: Blob, length: number): Promise<Uint8Array> {
  const sliced = blob.slice(0, length);
  if (typeof (sliced as Blob).arrayBuffer === "function") {
    return new Uint8Array(await (sliced as Blob).arrayBuffer());
  }
  const reader = new FileReader();
  const done = new Promise<ArrayBuffer>((resolve, reject) => {
    reader.onload = () => resolve(reader.result as ArrayBuffer);
    reader.onerror = () => reject(new Error("Could not read file bytes."));
  });
  reader.readAsArrayBuffer(sliced);
  return new Uint8Array(await done);
}

export async function validateAttachmentFile(
  file: Blob & { name?: string; type?: string },
  existingCount: number,
): Promise<ValidatedAttachment> {
  if (existingCount >= ATTACH_MAX_COUNT) {
    throw new Error("Too many attachments (max 6).");
  }
  if (file.size > ATTACH_MAX_BYTES) {
    throw new Error("File is too large (max 8 MB).");
  }
  const name = safeAttachmentName(String(file.name ?? "file"));
  const declared = String(file.type ?? "").toLowerCase();
  if (isBlockedAttachment(declared, name)) {
    throw new Error("SVG/HTML attachments are blocked.");
  }
  const head = await readHeadBytes(file as Blob, 16);
  const magic = detectMimeFromMagic(head);
  const isImageDeclared = declared.startsWith("image/");
  if (isImageDeclared) {
    if (!magic || !ALLOWED_IMAGE.has(magic)) {
      throw new Error("Image type not supported or spoofed.");
    }
    if (declared && declared !== magic && declared !== "") {
      throw new Error("Image MIME does not match file bytes.");
    }
    return {
      blob: file as Blob,
      name,
      mime: magic,
      kind: "image",
      blobId: `att-${Date.now()}-${Math.floor(Math.random() * 1e6)}`,
    };
  }
  if (!declared || declared.includes("..")) {
    throw new Error("File type is not supported.");
  }
  return {
    blob: file as Blob,
    name,
    mime: declared || "application/octet-stream",
    kind: "file",
    blobId: `att-${Date.now()}-${Math.floor(Math.random() * 1e6)}`,
  };
}

const urlByBlob = new Map<string, string>();

export function objectUrlForBlob(blobId: string, blob: Blob): string {
  revokeObjectUrl(blobId);
  const url = URL.createObjectURL(blob);
  urlByBlob.set(blobId, url);
  return url;
}

export function revokeObjectUrl(blobId: string): void {
  const prev = urlByBlob.get(blobId);
  if (prev) {
    try {
      URL.revokeObjectURL(prev);
    } catch {
      // Ignore revoke failures in tests.
    }
    urlByBlob.delete(blobId);
  }
}

export function revokeAllObjectUrls(): void {
  for (const id of [...urlByBlob.keys()]) revokeObjectUrl(id);
}

/** Encode a Blob as a data: URL for provider image_url parts. */
export function blobToDataUrl(blob: Blob): Promise<string> {
  if (typeof (blob as Blob).arrayBuffer === "function") {
    return (blob as Blob).arrayBuffer().then(
      (buf) =>
        new Promise<string>((resolve, reject) => {
          const reader = new FileReader();
          reader.onload = () => resolve(String(reader.result ?? ""));
          reader.onerror = () =>
            reject(new Error("Could not encode attachment."));
          reader.readAsDataURL(new Blob([buf], { type: blob.type }));
        }),
    );
  }
  return new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result ?? ""));
    reader.onerror = () => reject(new Error("Could not encode attachment."));
    reader.readAsDataURL(blob);
  });
}
