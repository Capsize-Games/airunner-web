export const AVATAR_MAX_PX = 256;
const ALLOWED_MIME = new Set(["image/jpeg", "image/png", "image/webp"]);

export type AvatarRejection =
  | "too_large"
  | "bad_type"
  | "bad_bytes"
  | "blocked_svg_html";

export function canProcessImages(): boolean {
  return (
    typeof createImageBitmap === "function" &&
    typeof document !== "undefined" &&
    typeof document.createElement === "function"
  );
}

export function sniffImageKind(
  bytes: Uint8Array,
): "jpeg" | "png" | "webp" | null {
  if (
    bytes.length >= 3 &&
    bytes[0] === 0xff &&
    bytes[1] === 0xd8 &&
    bytes[2] === 0xff
  ) {
    return "jpeg";
  }
  if (
    bytes.length >= 8 &&
    bytes[0] === 0x89 &&
    bytes[1] === 0x50 &&
    bytes[2] === 0x4e &&
    bytes[3] === 0x47 &&
    bytes[4] === 0x0d &&
    bytes[5] === 0x0a &&
    bytes[6] === 0x1a &&
    bytes[7] === 0x0a
  ) {
    return "png";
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
    return "webp";
  }
  return null;
}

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
  const head = new Uint8Array(await blobToBytes(file.slice(0, 12)));
  const kind = sniffImageKind(head);
  if (!kind) {
    const text = new TextDecoder().decode(head).toLowerCase();
    if (text.includes("<svg") || text.includes("<html")) {
      return { error: "blocked_svg_html" };
    }
    return { error: "bad_bytes" };
  }
  return { blob: file, mime: `image/${kind}` };
}

/** Center square-crop + downscale to a size-capped WebP/PNG Blob + MIME. */
export async function cropSquareResize(
  blob: Blob,
  maxPx = AVATAR_MAX_PX,
): Promise<{ blob: Blob; mime: string }> {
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
    if (!ctx) return { blob, mime: blob.type || "image/png" };
    ctx.drawImage(bitmap, sx, sy, side, side, 0, 0, out, out);
    const webpBlob = await new Promise<Blob | null>((resolve) => {
      canvas.toBlob(resolve, "image/webp", 0.85);
    });
    if (webpBlob && webpBlob.type === "image/webp") {
      return { blob: webpBlob, mime: "image/webp" };
    }
    const pngBlob = await new Promise<Blob | null>((resolve) => {
      canvas.toBlob(resolve, "image/png");
    });
    if (pngBlob) {
      return { blob: pngBlob, mime: pngBlob.type || "image/png" };
    }
    return { blob, mime: blob.type || "image/png" };
  } finally {
    bitmap.close();
  }
}
