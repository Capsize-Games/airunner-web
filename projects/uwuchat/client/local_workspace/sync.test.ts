// @vitest-environment jsdom
import { describe, expect, it } from "vitest";
import {
  isIdempotent,
  mergeSyncBundles,
  type SyncBundle,
} from "./sync";

function bundle(over: Partial<SyncBundle> = {}): SyncBundle {
  return {
    format: "uwuchat-local-sync-v2",
    schemaVersion: 2,
    exportedAt: "2026-12-08T00:00:00.000Z",
    revision: "r1",
    characters: [],
    threads: {},
    ...over,
  };
}

describe("sync merge (happy)", () => {
  it("two profiles converge across characters, v2 parts[], memories, and summaries", () => {
    const a = bundle({
      characters: [{ id: "char-1", name: "A", updatedAt: "2026-12-08T01:00:00Z" }],
      threads: {
        "char-1": [
          {
            id: "usr-1",
            role: "user",
            parts: [{ kind: "text", text: "hi" }],
            updatedAt: "2026-12-08T01:00:00Z",
          },
        ],
      },
      memories: [
        {
          id: "mem-1",
          characterId: "char-1",
          text: "likes tea",
          updatedAt: "2026-12-08T01:00:00Z",
        },
      ],
      summaries: [
        {
          characterId: "char-1",
          threadKey: "main",
          summary: "talked about tea",
          updatedAt: "2026-12-08T01:00:00Z",
        },
      ],
    });
    const b = bundle({
      characters: [{ id: "char-2", name: "B", updatedAt: "2026-12-08T01:00:00Z" }],
      threads: {
        "char-2": [
          {
            id: "usr-2",
            role: "user",
            parts: [{ kind: "text", text: "yo" }],
            updatedAt: "2026-12-08T01:00:00Z",
          },
        ],
      },
      memories: [
        {
          id: "mem-2",
          characterId: "char-2",
          text: "likes coffee",
          updatedAt: "2026-12-08T01:00:00Z",
        },
      ],
    });
    const merged = mergeSyncBundles(a, b);
    expect(merged.characters.length).toBe(2);
    expect(Object.keys(merged.threads).length).toBe(2);
    expect(merged.threads["char-1"][0].parts?.[0]).toEqual({ kind: "text", text: "hi" });
    expect(merged.memories.length).toBe(2);
    expect(merged.summaries.length).toBe(1);
    expect(merged.applied).toBeGreaterThan(0);
  });

  it("LWW keeps the newer record per id", () => {
    const oldRec = { id: "char-1", name: "Old", updatedAt: "2026-12-07T00:00:00Z" };
    const newRec = { id: "char-1", name: "New", updatedAt: "2026-12-08T00:00:00Z" };
    const merged = mergeSyncBundles(
      bundle({ characters: [oldRec] }),
      bundle({ characters: [newRec] }),
    );
    expect(merged.characters[0].name).toBe("New");
  });

  it("legacy char-*/usr-*/greet-* ids are preserved", () => {
    const merged = mergeSyncBundles(
      bundle({ characters: [{ id: "char-9", name: "Legacy" }] }),
      bundle({ threads: { "char-9": [{ id: "usr-5", role: "user" }] } }),
    );
    expect(merged.characters[0].id).toBe("char-9");
    expect(merged.threads["char-9"][0].id).toBe("usr-5");
  });
});

describe("sync merge (sad/bad)", () => {
  it("re-import of the same bundle is idempotent", () => {
    const b = bundle({
      characters: [{ id: "c1", name: "A", updatedAt: "2026-12-08T01:00:00Z" }],
      threads: { c1: [{ id: "m1", role: "user", updatedAt: "2026-12-08T01:00:00Z" }] },
      memories: [{ id: "mem1", characterId: "c1", text: "f", updatedAt: "2026-12-08T01:00:00Z" }],
    });
    expect(isIdempotent(b)).toBe(true);
  });

  it("conflicting edits on ANY content field surface the LOSING copy in conflicts", () => {
    const local = bundle({
      characters: [
        {
          id: "c1",
          name: "SameName",
          systemPrompt: "Mine prompt",
          updatedAt: "2026-12-08T01:00:00Z",
        },
      ],
    });
    const inc = bundle({
      characters: [
        {
          id: "c1",
          name: "SameName",
          systemPrompt: "Theirs prompt",
          updatedAt: "2026-12-08T02:00:00Z",
        },
      ],
    });
    const merged = mergeSyncBundles(local, inc);
    expect(merged.characters[0].systemPrompt).toBe("Theirs prompt");
    expect(merged.conflicts.length).toBe(1);
    expect(merged.conflicts[0].systemPrompt).toBe("Mine prompt");
  });

  it("tombstones apply to BOTH characters AND threads", () => {
    const local = bundle({
      characters: [
        { id: "c1", name: "A" },
        { id: "c2", name: "B" },
      ],
      threads: {
        c1: [{ id: "m1", role: "user" }],
        c2: [
          { id: "m2", role: "user", updatedAt: "2026-12-08T01:00:00Z" },
          { id: "m3", role: "assistant", updatedAt: "2026-12-08T01:00:00Z" },
        ],
      },
    });
    const inc = bundle({
      tombstones: [
        { id: "c1", deletedAt: "2026-12-08T03:00:00Z" },
        { id: "m2", deletedAt: "2026-12-08T03:00:00Z" },
      ],
    });
    const merged = mergeSyncBundles(local, inc);
    expect(merged.characters.map((c) => c.id)).toEqual(["c2"]);
    expect(merged.threads.c1).toBeUndefined();
    expect(merged.threads.c2.map((m) => m.id)).toEqual(["m3"]);
  });

  it("hostile records are rejected with zero partial merge", () => {
    const evil = bundle({
      characters: [
        { id: "__proto__", name: "evil" },
        { id: "ok", name: "Ok" },
      ],
      threads: { __proto__: [{ id: "m", role: "user" }] },
    });
    const merged = mergeSyncBundles(bundle(), evil);
    expect(merged.characters.map((c) => c.id)).toEqual(["ok"]);
    expect(Object.prototype.hasOwnProperty.call(merged.threads, "__proto__")).toBe(false);
  });
});
