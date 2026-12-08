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
  it("two profiles converge with zero lost records", () => {
    const a = bundle({
      characters: [{ id: "char-1", name: "A", updatedAt: "2026-12-08T01:00:00Z" }],
      threads: { "char-1": [{ id: "usr-1", role: "user", content: "hi" }] },
    });
    const b = bundle({
      characters: [{ id: "char-2", name: "B", updatedAt: "2026-12-08T01:00:00Z" }],
      threads: { "char-2": [{ id: "usr-2", role: "user", content: "yo" }] },
    });
    const merged = mergeSyncBundles(a, b);
    expect(merged.characters.length).toBe(2);
    expect(Object.keys(merged.threads).length).toBe(2);
    expect(merged.applied).toBeGreaterThan(0);
  });
  it("LWW keeps the newer record per id", () => {
    const oldRec = { id: "char-1", name: "Old", updatedAt: "2026-12-07T00:00:00Z" };
    const newRec = { id: "char-1", name: "New", updatedAt: "2026-12-08T00:00:00Z" };
    const merged = mergeSyncBundles(bundle({ characters: [oldRec] }), bundle({ characters: [newRec] }));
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
    });
    expect(isIdempotent(b)).toBe(true);
  });
  it("conflicting edits surface conflict copies", () => {
    const local = bundle({ characters: [{ id: "c1", name: "Mine", updatedAt: "2026-12-08T01:00:00Z" }] });
    const inc = bundle({ characters: [{ id: "c1", name: "Theirs", updatedAt: "2026-12-08T02:00:00Z" }] });
    const merged = mergeSyncBundles(local, inc);
    expect(merged.conflicts.length).toBe(1);
    expect(merged.characters.length).toBe(1);
  });
  it("tombstones propagate and resurrect nothing", () => {
    const local = bundle({ characters: [{ id: "c1", name: "A" }] });
    const inc = bundle({ characters: [], tombstones: [{ id: "c1", deletedAt: "2026-12-08T03:00:00Z" }] });
    const merged = mergeSyncBundles(local, inc);
    expect(merged.characters.length).toBe(0);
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
