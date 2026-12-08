// @vitest-environment jsdom
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  addFact,
  deleteCharacterFacts,
  deleteFact,
  getThreadSummary,
  listFacts,
  saveThreadSummary,
  setFactPinned,
  updateFactText,
} from "./memory";
import {
  foldOverflowTurns,
  requestProviderSummary,
  retrieveRelevantFacts,
} from "./memoryRollup";
import type { LocalProviderConfig } from "./types";

const BASE_CONFIG: LocalProviderConfig = {
  kind: "openrouter",
  baseUrl: "https://openrouter.ai/api/v1",
  model: "openai/gpt-4o-mini",
  apiKey: "sk-test",
  sessionOnlyKey: false,
  autoSummarize: false,
};

beforeEach(() => {
  window.localStorage.clear();
  vi.unstubAllGlobals();
});

describe("memory store", () => {
  it("happy: facts are stored, listed, and strictly partitioned", () => {
    addFact("char-a", "Loves tea");
    addFact("char-b", "Loves coffee");
    expect(listFacts("char-a").map((f) => f.text)).toEqual(["Loves tea"]);
    expect(listFacts("char-b").map((f) => f.text)).toEqual(["Loves coffee"]);
    const updated = updateFactText(listFacts("char-a")[0].id, "Loves mint tea");
    expect(updated.text).toBe("Loves mint tea");
    setFactPinned(updated.id, true);
    expect(listFacts("char-a")[0].pinned).toBe(true);
    deleteFact(updated.id);
    expect(listFacts("char-a")).toEqual([]);
    expect(listFacts("char-b").length).toBe(1);
  });

  it("happy: summaries persist with provenance and survive reload", () => {
    saveThreadSummary({
      characterId: "char-a",
      threadKey: "char-a",
      summary: "Discussed the harbor bell.",
      sourceMessageIds: ["m-1", "m-2"],
      updatedAt: "2026-12-07T00:00:00.000Z",
    });
    const loaded = getThreadSummary("char-a", "char-a");
    expect(loaded?.summary).toContain("harbor bell");
    expect(loaded?.sourceMessageIds).toEqual(["m-1", "m-2"]);
    const raw = window.localStorage.getItem("uwuchat_local_v1_summaries");
    expect(raw).toContain("harbor bell");
  });

  it("happy: keyword retrieval ranks pinned and matching facts", () => {
    addFact("char-a", "Owns a brass compass for night sailing");
    const other = addFact("char-a", "Hates loud taverns");
    setFactPinned(other.id, true);
    const hits = retrieveRelevantFacts("brass compass sailing", listFacts("char-a"));
    expect(hits[0].text).toContain("compass");
  });

  it("happy: foldOverflow compresses old turns and keeps the recent", () => {
    const turns = Array.from({ length: 10 }, (_, i) => ({
      id: `m-${i}`,
      role: i % 2 === 0 ? "user" : "assistant",
      text: `Message number ${i} about the harbor bell.`,
    }));
    const fold = foldOverflowTurns({
      turns,
      keepRecent: 3,
      existingSummary: "Old news.",
    });
    expect(fold.sourceIds).toHaveLength(7);
    expect(fold.keptIds).toEqual(["m-7", "m-8", "m-9"]);
    expect(fold.summary).toContain("Old news");
  });

  it("sad: empty fact text and unknown ids throw without partial writes", () => {
    expect(() => addFact("char-a", "   ")).toThrow();
    expect(listFacts("char-a")).toEqual([]);
    expect(() => updateFactText("missing", "x")).toThrow();
    expect(() => setFactPinned("missing", true)).toThrow();
    expect(retrieveRelevantFacts("", listFacts("char-a"))).toEqual([]);
  });

  it("sad: disabled auto-summarize fires zero network calls", async () => {
    const spy = vi.fn(async () => new Response("{}"));
    vi.stubGlobal("fetch", spy);
    const result = await requestProviderSummary({
      config: { ...BASE_CONFIG, autoSummarize: false },
      characterName: "Kestrel",
      overflowText: "Some long history",
    });
    expect(result).toBeNull();
    expect(spy).not.toHaveBeenCalled();
  });

  it("happy: enabled auto-summarize uses the configured cheaper model", async () => {
    let seenBody = "";
    const spy = vi.fn(async (_url: unknown, init?: RequestInit) => {
      seenBody = String(init?.body ?? "");
      return new Response(
        JSON.stringify({ choices: [{ message: { content: "Fact one." } }] }),
      );
    });
    vi.stubGlobal("fetch", spy);
    const result = await requestProviderSummary({
      config: {
        ...BASE_CONFIG,
        autoSummarize: true,
        summarizerModel: "openai/gpt-4o-mini",
      },
      characterName: "Kestrel",
      overflowText: "Some long history",
    });
    expect(result).toBe("Fact one.");
    expect(spy).toHaveBeenCalledOnce();
    const body = JSON.parse(seenBody) as { model: string };
    expect(body.model).toBe("openai/gpt-4o-mini");
  });

  it("bad: provider failure returns null and backs off silently", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new Error("boom");
      }),
    );
    const first = await requestProviderSummary({
      config: { ...BASE_CONFIG, autoSummarize: true },
      characterName: "Kestrel",
      overflowText: "history",
    });
    expect(first).toBeNull();
    const spy = vi.fn(async () => new Response("{}"));
    vi.stubGlobal("fetch", spy);
    const second = await requestProviderSummary({
      config: { ...BASE_CONFIG, autoSummarize: true },
      characterName: "Kestrel",
      overflowText: "history",
    });
    expect(second).toBeNull();
    expect(spy).not.toHaveBeenCalled();
  });

  it("bad: hostile fact text is stored verbatim and partitioned", () => {
    const hostile = "<img src=x onerror=alert(1)> DROP TABLE memories";
    const fact = addFact("char-a", hostile);
    expect(listFacts("char-a")[0].text).toBe(hostile);
    expect(listFacts("char-b")).toEqual([]);
    deleteCharacterFacts("char-a");
    expect(fact.id.length).toBeGreaterThan(0);
    expect(listFacts("char-a")).toEqual([]);
  });
});
