// @vitest-environment jsdom
import "fake-indexeddb/auto";
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  cropSquareResize,
  deleteAvatarBlob,
  getAvatarObjectUrl,
  loadAvatarBlob,
  revokeAvatarUrl,
  saveAvatarBlob,
  sniffImageKind,
  validateAvatarFile,
} from "./avatarStore";

function bytesFor(kind: "jpeg" | "png" | "webp" | "svg" | "gif"): Uint8Array<ArrayBuffer> {
  if (kind === "jpeg") return new Uint8Array([0xff, 0xd8, 0xff, 0xe0, 1, 2, 3, 4, 5, 6, 7, 8]);
  if (kind === "png") {
    return new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 1, 2, 3, 4]);
  }
  if (kind === "webp") {
    return new Uint8Array([0x52, 0x49, 0x46, 0x46, 10, 0, 0, 0, 0x57, 0x45, 0x42, 0x50]);
  }
  if (kind === "svg") {
    return new TextEncoder().encode("<svg xmlns='x'></svg>padding!");
  }
  return new Uint8Array([0x47, 0x49, 0x46, 0x38, 0x39, 0x61, 1, 2, 3, 4, 5, 6]);
}

function fileFor(kind: "jpeg" | "png" | "webp" | "svg" | "gif", name: string, mime: string): File {
  return new File([bytesFor(kind)], name, { type: mime });
}

beforeEach(() => {
  window.localStorage.clear();
  vi.unstubAllGlobals();
});

describe("avatarStore", () => {
  it("happy: jpeg/png/webp pass magic-byte validation", async () => {
    for (const [kind, mime] of [
      ["jpeg", "image/jpeg"],
      ["png", "image/png"],
      ["webp", "image/webp"],
    ] as const) {
      const checked = await validateAvatarFile(fileFor(kind, `a.${kind}`, mime));
      expect(checked.error).toBeUndefined();
      expect(checked.blob).toBeInstanceOf(File);
    }
    expect(sniffImageKind(bytesFor("gif"))).toBeNull();
  });

  it("happy: avatar Blob round-trips through IndexedDB and deletes", async () => {
    const checked = await validateAvatarFile(fileFor("png", "a.png", "image/png"));
    const id = await saveAvatarBlob(checked.blob as Blob, checked.mime as string);
    expect(typeof id).toBe("string");
    const loaded = await loadAvatarBlob(id);
    expect(loaded).toBeInstanceOf(Blob);
    await deleteAvatarBlob(id);
    expect(await loadAvatarBlob(id)).toBeNull();
  });

  it("happy: cropSquareResize returns { blob, mime } and saveAvatarBlob stores re-encoded MIME", async () => {
    const fakeBitmap = { width: 512, height: 256, close: vi.fn() };
    vi.stubGlobal("createImageBitmap", vi.fn(async () => fakeBitmap));
    const origCreate = document.createElement.bind(document);
    vi.spyOn(document, "createElement").mockImplementation(((tag: string) => {
      if (tag !== "canvas") return origCreate(tag);
      return {
        width: 0,
        height: 0,
        getContext: () => ({ drawImage: vi.fn() }),
        toBlob: (cb: (b: Blob | null) => void, mime: string) =>
          cb(new Blob([new Uint8Array([1, 2, 3])], { type: mime })),
      } as unknown as HTMLCanvasElement;
    }) as typeof document.createElement);
    const resized = await cropSquareResize(
      new Blob([bytesFor("jpeg")], { type: "image/jpeg" }),
    );
    expect(resized.mime).toBe("image/webp");
    const id = await saveAvatarBlob(resized);
    const loaded = await loadAvatarBlob(id);
    expect(loaded?.type).toBe("image/webp");
    revokeAvatarUrl(id);
    vi.restoreAllMocks();
  });

  it("happy: revokeAvatarUrl clears cached object URLs cleanly", async () => {
    vi.stubGlobal("URL", {
      ...URL,
      createObjectURL: vi.fn(() => "blob:mock-avatar"),
      revokeObjectURL: vi.fn(),
    });
    const checked = await validateAvatarFile(fileFor("png", "a.png", "image/png"));
    const id = await saveAvatarBlob(checked.blob as Blob, checked.mime as string);
    expect(await getAvatarObjectUrl(id)).toBe("blob:mock-avatar");
    revokeAvatarUrl(id);
  });

  it("sad: oversized files and unknown types are rejected", async () => {
    const big = await validateAvatarFile(fileFor("png", "a.png", "image/png"), 4);
    expect(big.error).toBe("too_large");
    const gif = await validateAvatarFile(fileFor("gif", "a.gif", "image/gif"));
    expect(gif.error).toBe("bad_type");
  });

  it("bad: SVG/HTML uploads are blocked even when disguised", async () => {
    const svgExt = await validateAvatarFile(
      new File([bytesFor("png")], "evil.svg", { type: "image/png" }),
    );
    expect(svgExt.error).toBe("blocked_svg_html");
    const svgMime = await validateAvatarFile(
      fileFor("svg", "a.png", "image/svg+xml"),
    );
    expect(svgMime.error).toBe("blocked_svg_html");
    const htmlBytes = new File(
      [new TextEncoder().encode("<html><body>x</body></html>")],
      "a.png",
      { type: "image/png" },
    );
    expect((await validateAvatarFile(htmlBytes)).error).toBe("blocked_svg_html");
  });
});
