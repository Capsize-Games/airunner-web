// @vitest-environment jsdom
import { describe, expect, it } from "vitest";
import {
  detectMimeFromMagic,
  isBlockedAttachment,
  safeAttachmentName,
  validateAttachmentFile,
} from "./attachments";

function pngBytes(): Uint8Array {
  return new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 1, 2]);
}

function jpegBytes(): Uint8Array {
  return new Uint8Array([0xff, 0xd8, 0xff, 0xe0, 0, 1, 2, 3]);
}

function textBytes(): Uint8Array {
  return new Uint8Array([0x68, 0x65, 0x6c, 0x6c, 0x6f]);
}

describe("attachments validation", () => {
  it("happy: accepts PNG with matching MIME", async () => {
    const blob = new Blob([pngBytes() as BlobPart], { type: "image/png" }) as Blob & {
      name: string;
    };
    (blob as { name: string }).name = "photo.png";
    const out = await validateAttachmentFile(blob, 0);
    expect(out.kind).toBe("image");
    expect(out.mime).toBe("image/png");
  });

  it("sad: rejects oversized file and too many attachments", async () => {
    const big = new Blob([new Uint8Array(9_000_000) as BlobPart], {
      type: "image/png",
    }) as Blob & { name: string };
    (big as { name: string }).name = "big.png";
    await expect(validateAttachmentFile(big, 0)).rejects.toThrow(/8 MB/);
    const small = new Blob([pngBytes() as BlobPart], { type: "image/png" }) as Blob & {
      name: string;
    };
    (small as { name: string }).name = "a.png";
    await expect(validateAttachmentFile(small, 6)).rejects.toThrow(/max 6/i);
  });

  it("bad: blocks SVG/HTML and spoofed magic bytes", async () => {
    expect(isBlockedAttachment("image/svg+xml", "evil.svg")).toBe(true);
    expect(isBlockedAttachment("text/html", "page.html")).toBe(true);
    expect(detectMimeFromMagic(textBytes())).toBeNull();
    expect(detectMimeFromMagic(jpegBytes())).toBe("image/jpeg");
    const spoof = new Blob([textBytes() as BlobPart], { type: "image/png" }) as Blob & {
      name: string;
    };
    (spoof as { name: string }).name = "spoof.png";
    await expect(validateAttachmentFile(spoof, 0)).rejects.toThrow();
  });

  it("bad: hostile filenames are neutralized", () => {
    expect(safeAttachmentName("../../etc/passwd")).toBe("passwd");
    expect(safeAttachmentName("a<b>.png")).not.toContain("<");
  });
});
