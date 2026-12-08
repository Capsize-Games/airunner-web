// @vitest-environment jsdom
import "fake-indexeddb/auto";
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  deleteAttachmentBlobs,
  detectMimeFromMagic,
  isBlockedAttachment,
  loadAttachmentObjectUrl,
  persistPendingAttachments,
  revokeAllObjectUrls,
  safeAttachmentName,
  validateAttachmentFile,
} from "./attachments";
import { deleteLocalDatabase } from "./idb";

function pngBytes(): Uint8Array {
  return new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 1, 2]);
}

function truncatedPngHeader(): Uint8Array {
  return new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x00, 0x00, 0x00, 0x00]);
}

function jpegBytes(): Uint8Array {
  return new Uint8Array([0xff, 0xd8, 0xff, 0xe0, 0, 1, 2, 3]);
}

function badJpegHeader(): Uint8Array {
  return new Uint8Array([0xff, 0xd8, 0x00, 0xe0]);
}

function textBytes(): Uint8Array {
  return new Uint8Array([0x68, 0x65, 0x6c, 0x6c, 0x6f]);
}

beforeEach(async () => {
  await deleteLocalDatabase();
  revokeAllObjectUrls();
});

describe("attachments validation", () => {
  it("happy: accepts PNG with matching MIME and safe empty-MIME extensions", async () => {
    const blob = new Blob([pngBytes() as BlobPart], { type: "image/png" }) as Blob & {
      name: string;
    };
    blob.name = "photo.png";
    const out = await validateAttachmentFile(blob, 0);
    expect(out.kind).toBe("image");
    expect(out.mime).toBe("image/png");

    for (const [ext, expectedMime] of [
      [".md", "text/markdown"],
      [".txt", "text/plain"],
      [".json", "application/json"],
      [".csv", "text/csv"],
    ] as const) {
      const doc = new Blob(["# ok" as BlobPart], { type: "" }) as Blob & {
        name: string;
      };
      doc.name = `notes${ext}`;
      const res = await validateAttachmentFile(doc, 0);
      expect(res.kind).toBe("file");
      expect(res.mime).toBe(expectedMime);
    }
  });

  it("sad: rejects oversized file, too many attachments, and unknown empty-MIME ext", async () => {
    const big = new Blob([new Uint8Array(9_000_000) as BlobPart], {
      type: "image/png",
    }) as Blob & { name: string };
    big.name = "big.png";
    await expect(validateAttachmentFile(big, 0)).rejects.toThrow(/8 MB/);

    const small = new Blob([pngBytes() as BlobPart], { type: "image/png" }) as Blob & {
      name: string;
    };
    small.name = "a.png";
    await expect(validateAttachmentFile(small, 6)).rejects.toThrow(/max 6/i);

    const unknown = new Blob(["abc" as BlobPart], { type: "" }) as Blob & {
      name: string;
    };
    unknown.name = "payload.exe";
    await expect(validateAttachmentFile(unknown, 0)).rejects.toThrow(/not supported/);
  });

  it("bad: checks full 8-byte PNG, 3-byte JPEG, and blocks spoofed SVG/HTML bytes", async () => {
    expect(isBlockedAttachment("image/svg+xml", "evil.svg")).toBe(true);
    expect(isBlockedAttachment("text/html", "page.html")).toBe(true);
    expect(detectMimeFromMagic(textBytes())).toBeNull();
    expect(detectMimeFromMagic(truncatedPngHeader())).toBeNull();
    expect(detectMimeFromMagic(badJpegHeader())).toBeNull();
    expect(detectMimeFromMagic(jpegBytes())).toBe("image/jpeg");

    const spoof = new Blob([textBytes() as BlobPart], { type: "image/png" }) as Blob & {
      name: string;
    };
    spoof.name = "spoof.png";
    await expect(validateAttachmentFile(spoof, 0)).rejects.toThrow();

    for (const payload of [
      "<svg onload=alert(1)>",
      "  <!DOCTYPE html><html>",
      "\uFEFF<html><body>xss</body></html>",
    ]) {
      const disguised = new Blob([payload as BlobPart], { type: "" }) as Blob & {
        name: string;
      };
      disguised.name = "notes.txt";
      await expect(validateAttachmentFile(disguised, 0)).rejects.toThrow(/SVG\/HTML/);
    }
  });

  it("bad: hostile filenames are neutralized", () => {
    expect(safeAttachmentName("../../etc/passwd")).toBe("passwd");
    expect(safeAttachmentName("a<b>.png")).not.toContain("<");
  });

  it("happy: IDB attachment helpers persist, create tracked object URL, and revoke/delete", async () => {
    const createSpy = vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:test-1");
    const revokeSpy = vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
    const blob = new Blob([pngBytes() as BlobPart], { type: "image/png" });
    await persistPendingAttachments([
      { blobId: "att-1", blob, mime: "image/png", name: "a.png" },
    ]);
    const url = await loadAttachmentObjectUrl("att-1");
    expect(url).toBe("blob:test-1");
    expect(createSpy).toHaveBeenCalledTimes(1);
    await deleteAttachmentBlobs(["att-1"]);
    expect(revokeSpy).toHaveBeenCalledWith("blob:test-1");
    expect(await loadAttachmentObjectUrl("att-1")).toBeNull();
    createSpy.mockRestore();
    revokeSpy.mockRestore();
  });
});
