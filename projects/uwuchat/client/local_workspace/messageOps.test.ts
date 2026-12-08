import { describe, expect, it } from "vitest";
import {
  buildThreadIndex,
  forkDownstream,
  forkFrom,
  listBranches,
  searchThread,
  tokenize,
  truncateAfter,
  visibleMessages,
} from "./messageOps";
import type { LocalMessage } from "./types";

function msg(
  id: string,
  role: "user" | "assistant",
  text: string,
  extra?: Partial<LocalMessage>,
): LocalMessage {
  return {
    id,
    role,
    parts: [{ kind: "text", text }],
    createdAt: `2026-01-01T00:00:${id.slice(-2)}Z`,
    ...extra,
  };
}

const THREAD: LocalMessage[] = [
  msg("m-01", "assistant", "Hello there"),
  msg("m-02", "user", "Tell me about stars"),
  msg("m-03", "assistant", "Stars are suns"),
  msg("m-04", "user", "More about red giants"),
  msg("m-05", "assistant", "Red giants expand"),
];

describe("messageOps (happy paths)", () => {
  it("shows every non-deleted trunk message by default", () => {
    expect(visibleMessages(THREAD, null).map((m) => m.id)).toEqual([
      "m-01",
      "m-02",
      "m-03",
      "m-04",
      "m-05",
    ]);
  });

  it("forks downstream replies on edit, keeping the edited trunk", () => {
    const forked = forkDownstream(THREAD, "m-02", "fork-1");
    const edited = forked.map((m) =>
      m.id === "m-02" ? { ...m, parts: [{ kind: "text" as const, text: "edited" }] } : m,
    );
    expect(visibleMessages(edited, null).map((m) => m.id)).toEqual([
      "m-01",
      "m-02",
    ]);
    const branch = visibleMessages(edited, "fork-1");
    expect(branch.map((m) => m.id)).toEqual(["m-03", "m-04", "m-05"]);
    expect(branch[0].parentId).toBe("m-02");
    expect(listBranches(edited).map((b) => b.id)).toEqual([null, "fork-1"]);
  });

  it("moves a reply and its tail into a fork on regenerate-from", () => {
    const forked = forkFrom(THREAD, "m-03", "fork-2");
    expect(visibleMessages(forked, null).map((m) => m.id)).toEqual([
      "m-01",
      "m-02",
    ]);
    expect(visibleMessages(forked, "fork-2").map((m) => m.id)).toEqual([
      "m-03",
      "m-04",
      "m-05",
    ]);
  });

  it("truncates after an anchor for retry-in-place", () => {
    expect(truncateAfter(THREAD, "m-03").map((m) => m.id)).toEqual([
      "m-01",
      "m-02",
      "m-03",
    ]);
  });

  it("finds thread matches in order", () => {
    const index = buildThreadIndex(THREAD);
    expect(searchThread(THREAD, index, "stars")).toEqual(["m-02", "m-03"]);
    expect(searchThread(THREAD, index, "RED giants")).toEqual([
      "m-04",
      "m-05",
    ]);
    expect(searchThread(THREAD, index, "stars giants")).toEqual([]);
  });
});

describe("messageOps (sad paths)", () => {
  it("hides tombstones but preserves them for sync", () => {
    const deleted = THREAD.map((m) =>
      m.id === "m-03" ? { ...m, deletedAt: "2026-01-02T00:00:00Z" } : m,
    );
    expect(visibleMessages(deleted, null).map((m) => m.id)).toEqual([
      "m-01",
      "m-02",
      "m-04",
      "m-05",
    ]);
    expect(deleted.find((m) => m.id === "m-03")?.deletedAt).toBeTruthy();
  });

  it("returns empty results for empty or unknown queries", () => {
    const index = buildThreadIndex(THREAD);
    expect(searchThread(THREAD, index, "")).toEqual([]);
    expect(searchThread(THREAD, index, "   ")).toEqual([]);
    expect(searchThread(THREAD, index, "zyzxq")).toEqual([]);
  });

  it("leaves unknown ids untouched", () => {
    expect(forkDownstream(THREAD, "nope", "f")).toBe(THREAD);
    expect(forkFrom(THREAD, "nope", "f")).toBe(THREAD);
    expect(truncateAfter(THREAD, "nope")).toBe(THREAD);
  });
});

describe("messageOps (bad input)", () => {
  it("treats hostile query text as plain tokens, never a regex", () => {
    const index = buildThreadIndex(THREAD);
    expect(searchThread(THREAD, index, "(stars|.*)+")).toEqual([
      "m-02",
      "m-03",
    ]);
    expect(searchThread(THREAD, index, "\\d+ [a-z]{1,1000}")).toEqual([]);
  });

  it("caps oversized queries without hanging", () => {
    const index = buildThreadIndex(THREAD);
    const start = Date.now();
    const out = searchThread(THREAD, index, `stars ${"stars ".repeat(20000)}`);
    expect(Date.now() - start).toBeLessThan(1000);
    expect(out).toEqual(["m-02", "m-03"]);
  });

  it("tokenizes unicode safely without lookbehind", () => {
    expect(tokenize("Grüße, Gérard! 123")).toContain("grüße");
    expect(tokenize("hi")).toEqual(["hi"]);
  });
});
