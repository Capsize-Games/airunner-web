import { act, renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { useLocalPersistence } from "../hooks/useLocalPersistence";
import { useLocalThreadOps } from "../hooks/useLocalThreadOps";
import { useThreadSearch } from "../hooks/useThreadSearch";
import * as localSync from "./localSync";
import * as workspaceStore from "./workspaceStore";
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
import type { LocalCharacter, LocalMessage } from "./types";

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

describe("hooks: threadOps, persistence, search", () => {
  const CHAR: LocalCharacter = {
    id: "c1",
    name: "UwU",
    tagline: "t",
    systemPrompt: "s",
    greeting: "Hello!",
    accent: "#38bdf8",
    temperature: 0.7,
    createdAt: "2026-01-01T00:00:00Z",
  };

  it("deleteMessage soft-deletes greet-* when other messages exist and resets only when sole active", () => {
    const onErr = vi.fn();
    const { result } = renderHook(() =>
      useLocalThreadOps(vi.fn(), "empty", onErr),
    );
    act(() => {
      result.current.seedThread(CHAR);
      result.current.appendMessage("c1", msg("u1", "user", "keep me"));
    });
    const greetId = result.current.threads.c1[0].id;
    act(() => result.current.deleteMessage(CHAR, greetId));
    expect(result.current.threads.c1.find((m) => m.id === "u1")).toBeDefined();
    expect(result.current.threads.c1.find((m) => m.id === greetId)?.deletedAt).toBeTruthy();

    act(() => {
      result.current.clearThread(CHAR);
    });
    const soleGreetId = result.current.threads.c1[0].id;
    act(() => result.current.deleteMessage(CHAR, soleGreetId));
    expect(result.current.threads.c1).toHaveLength(1);
    expect(result.current.threads.c1[0].deletedAt).toBeUndefined();
  });

  it("appendMessage and updateMessage preserve tombstones and inactive branches", () => {
    const { result } = renderHook(() => useLocalThreadOps(vi.fn(), "empty"));
    act(() => {
      result.current.replaceThreads({
        c1: [
          msg("m1", "user", "trunk"),
          msg("m2", "assistant", "deleted", { deletedAt: "2026-01-02T00:00:00Z" }),
          msg("m3", "assistant", "forked", { branchId: "fork-1" }),
        ],
      });
      result.current.appendMessage("c1", msg("m4", "user", "new"));
      result.current.updateMessage("c1", "m1", (m) => ({
        ...m,
        parts: [{ kind: "text", text: "updated" }],
      }));
    });
    expect(result.current.threads.c1.map((m) => m.id)).toEqual([
      "m1",
      "m2",
      "m3",
      "m4",
    ]);
    expect(result.current.threads.c1[1].deletedAt).toBeTruthy();
    expect(result.current.threads.c1[2].branchId).toBe("fork-1");
  });

  it("surfaces saveThreadMeta failures via onStorageError", async () => {
    vi.spyOn(workspaceStore, "saveThreadMeta").mockRejectedValueOnce(new Error("idb down"));
    const onErr = vi.fn();
    const { result } = renderHook(() => useLocalThreadOps(vi.fn(), "empty", onErr));
    act(() => result.current.setActiveBranch("c1", "fork-1"));
    await waitFor(() => expect(onErr).toHaveBeenCalledWith("save-failed"));
    vi.restoreAllMocks();
  });

  it("useLocalPersistence updates lastSaved on external write so sibling tabs do not loop", async () => {
    let listener: ((s: localSync.LocalSignal) => void) | null = null;
    vi.spyOn(localSync, "onLocalSignal").mockImplementation((cb) => {
      listener = cb;
      return () => {};
    });
    const saveSpy = vi.spyOn(workspaceStore, "saveWorkspaceToIDB").mockResolvedValue();
    const loaded = {
      characters: [CHAR],
      threads: { c1: [msg("m1", "user", "synced")] },
      branches: { c1: null },
    };
    vi.spyOn(workspaceStore, "loadWorkspaceFromIDB").mockResolvedValue(loaded);

    const { rerender } = renderHook(
      (props: { chars: LocalCharacter[]; threads: Record<string, LocalMessage[]> }) =>
        useLocalPersistence(true, true, props.chars, props.threads, { c1: null }, vi.fn(), (d) => {
          rerender({ chars: d.characters, threads: d.threads });
        }),
      { initialProps: { chars: [] as LocalCharacter[], threads: {} as Record<string, LocalMessage[]> } },
    );
    saveSpy.mockClear();
    await act(async () => {
      listener?.("uwuchat-write");
    });
    expect(saveSpy).not.toHaveBeenCalled();
    vi.restoreAllMocks();
  });

  it("useThreadSearch filters to active branch by default and switches branch/char on hit", () => {
    const switchChar = vi.fn();
    const switchBranch = vi.fn();
    const threads = {
      c1: [
        msg("m1", "user", "trunk nebula"),
        msg("m2", "assistant", "branch nebula", { branchId: "b1" }),
      ],
    };
    const { result: scoped } = renderHook(() =>
      useThreadSearch([CHAR], threads, "c1", switchChar),
    );
    act(() => scoped.current.setQuery("nebula"));
    expect(scoped.current.hits.map((h) => h.id)).toEqual(["m1"]);

    const { result: allBranches } = renderHook(() =>
      useThreadSearch([CHAR], threads, "c1", switchChar, {
        activeBranch: null,
        onSwitchBranch: switchBranch,
        includeAllBranches: true,
      }),
    );
    act(() => allBranches.current.setQuery("nebula"));
    expect(allBranches.current.hits.map((h) => h.id)).toEqual(["m1", "m2"]);
    act(() => allBranches.current.jump(1));
    expect(switchBranch).toHaveBeenCalledWith("c1", "b1");
  });
});
