// @vitest-environment jsdom
import "fake-indexeddb/auto";
import { beforeEach, describe, expect, it } from "vitest";
import {
  LOCAL_DB_NAME,
  deleteLocalDatabase,
  deleteRecord,
  estimateLocalBytes,
  getAllRecords,
  getRecord,
  listMessages,
  putRecord,
} from "./idb";
import type { LocalCharacter, StoredMessage } from "./types";

function stored(id: string, charId: string, text: string): StoredMessage {
  return {
    id,
    characterId: charId,
    role: "user",
    parts: [{ kind: "text", text }],
    createdAt: `2026-12-01T00:00:0${id.slice(-1)}Z`,
  };
}

const CHAR: LocalCharacter = {
  id: "char-1",
  name: "UwU",
  tagline: "t",
  systemPrompt: "s",
  greeting: "hi",
  accent: "#38bdf8",
  temperature: 0.7,
  createdAt: "2026-12-01T00:00:00.000Z",
};

describe("idb (happy paths)", () => {
  beforeEach(async () => {
    await deleteLocalDatabase().catch(() => {});
  });

  it("round-trips characters and lists messages in createdAt order", async () => {
    await putRecord("characters", CHAR);
    await putRecord("messages", stored("m-2", "char-1", "second"));
    await putRecord("messages", stored("m-1", "char-1", "first"));
    expect(await getRecord("characters", "char-1")).toMatchObject({
      id: "char-1",
      name: "UwU",
    });
    const list = await listMessages("char-1");
    expect(list.map((m) => m.id)).toEqual(["m-1", "m-2"]);
  });

  it("isolates threads per character via the byCharacter index", async () => {
    await putRecord("messages", stored("a-1", "char-a", "hello"));
    await putRecord("messages", stored("b-1", "char-b", "world"));
    expect((await listMessages("char-a")).map((m) => m.id)).toEqual(["a-1"]);
    expect((await listMessages("char-b")).map((m) => m.id)).toEqual(["b-1"]);
  });

  it("estimates bytes and counts visible messages", async () => {
    await putRecord("characters", CHAR);
    await putRecord("messages", stored("m-1", "char-1", "hi"));
    await putRecord("messages", {
      ...stored("m-2", "char-1", "gone"),
      deletedAt: "2026-12-02T00:00:00Z",
    });
    const est = await estimateLocalBytes();
    expect(est.characterCount).toBe(1);
    expect(est.messageCount).toBe(1);
    expect(est.bytes).toBeGreaterThan(0);
  });

  it("wipes the whole database cleanly and reopens fresh", async () => {
    await putRecord("characters", CHAR);
    await deleteLocalDatabase();
    expect(await getAllRecords("characters")).toEqual([]);
    await putRecord("characters", CHAR);
    expect(await getAllRecords("characters")).toHaveLength(1);
    expect(indexedDB).toBeTruthy();
    expect(LOCAL_DB_NAME).toBe("uwuchat-local");
  });

  it("deletes single records", async () => {
    await putRecord("characters", CHAR);
    await deleteRecord("characters", "char-1");
    expect(await getRecord("characters", "char-1")).toBeNull();
  });
});

describe("idb (sad paths)", () => {
  beforeEach(async () => {
    await deleteLocalDatabase().catch(() => {});
  });

  it("returns null/empty for missing data", async () => {
    expect(await getRecord("characters", "missing")).toBeNull();
    expect(await listMessages("missing")).toEqual([]);
    const est = await estimateLocalBytes();
    expect(est).toEqual({ bytes: 0, characterCount: 0, messageCount: 0 });
  });
});

describe("idb (bad input)", () => {
  beforeEach(async () => {
    await deleteLocalDatabase().catch(() => {});
  });

  it("rejects non-cloneable values instead of partial writes", async () => {
    await expect(
      putRecord("characters", { id: "x", fn: () => {} }),
    ).rejects.toThrow();
    expect(await getRecord("characters", "x")).toBeNull();
  });
});
