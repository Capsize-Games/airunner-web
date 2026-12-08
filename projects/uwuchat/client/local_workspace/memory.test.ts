// @vitest-environment jsdom
import "fake-indexeddb/auto";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { persistRollingSummary } from "./assembledChat";
import { listMemoryRecords, listSummaryRecords } from "./idb";
import {
  addFact,
  clearMemoryMirror,
  deleteCharacterFacts,
  deleteFact,
  getThreadSummary,
  hydrateMemoryFromIDB,
  listFacts,
  saveThreadSummaryAsync,
  setFactPinned,
  updateFactText,
} from "./memory";
import {
  extractDurableFacts,
  foldOverflowTurns,
  requestProviderSummary,
  retrieveFactsWithEmbeddings,
  retrieveRelevantFacts,
} from "./memoryRollup";
import {
  clearDraftMirror,
  hydrateDraftsFromIDB,
  loadDraft,
  saveDraftAsync,
} from "./persona";
import type { LocalCharacter, LocalMessage, LocalProviderConfig } from "./types";
import { clearAllBrowserUwUChatData } from "./workspaceStore";

const BASE_CONFIG: LocalProviderConfig = {
  kind: "openrouter",
  baseUrl: "https://openrouter.ai/api/v1",
  model: "openai/gpt-4o-mini",
  apiKey: "sk-test",
  sessionOnlyKey: false,
  autoSummarize: false,
};

const CHAR: LocalCharacter = {
  id: "char-a",
  name: "Kestrel",
  tagline: "t",
  systemPrompt: "s",
  greeting: "hi",
  accent: "#38bdf8",
  temperature: 0.7,
  createdAt: "2026-12-07T00:00:00.000Z",
};

beforeEach(async () => {
  window.localStorage.clear();
  clearMemoryMirror();
  clearDraftMirror();
  await clearAllBrowserUwUChatData();
  vi.unstubAllGlobals();
});

describe("memory & drafts IDB store", () => {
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

  it("happy: summaries persist in IDB with provenance and survive reload", async () => {
    await saveThreadSummaryAsync({
      characterId: "char-a",
      threadKey: "char-a",
      summary: "Discussed the harbor bell.",
      sourceMessageIds: ["m-1", "m-2"],
      updatedAt: "2026-12-07T00:00:00.000Z",
    });
    expect(window.localStorage.getItem("uwuchat_local_v1_summaries")).toBeNull();
    clearMemoryMirror();
    await hydrateMemoryFromIDB();
    const loaded = getThreadSummary("char-a", "char-a");
    expect(loaded?.summary).toContain("harbor bell");
    expect(loaded?.sourceMessageIds).toEqual(["m-1", "m-2"]);
    expect((await listSummaryRecords())[0].summary).toContain("harbor bell");
  });

  it("happy: migrates legacy localStorage memories, summaries, and drafts into IDB idempotently", async () => {
    window.localStorage.setItem(
      "uwuchat_local_v1_memories",
      JSON.stringify([
        {
          id: "f-leg",
          characterId: "char-a",
          text: "Legacy tea",
          pinned: false,
          createdAt: "2026-12-01T00:00:00Z",
          updatedAt: "2026-12-01T00:00:00Z",
        },
      ]),
    );
    window.localStorage.setItem(
      "uwuchat_local_v1_summaries",
      JSON.stringify([
        {
          characterId: "char-a",
          threadKey: "char-a",
          summary: "Legacy summary",
          sourceMessageIds: ["m-1"],
          updatedAt: "2026-12-01T00:00:00Z",
        },
      ]),
    );
    window.localStorage.setItem("uwuchat_local_v1_draft_char-a", "legacy draft");

    await hydrateMemoryFromIDB();
    await hydrateDraftsFromIDB();
    expect(window.localStorage.getItem("uwuchat_local_v1_memories")).toBeNull();
    expect(window.localStorage.getItem("uwuchat_local_v1_summaries")).toBeNull();
    expect(window.localStorage.getItem("uwuchat_local_v1_draft_char-a")).toBeNull();
    expect((await listMemoryRecords()).map((f) => f.id)).toEqual(["f-leg"]);
    expect(loadDraft("char-a")).toBe("legacy draft");

    await saveDraftAsync("char-a", "updated draft");
    clearDraftMirror();
    await hydrateDraftsFromIDB();
    expect(loadDraft("char-a")).toBe("updated draft");
  });

  it("happy: keyword retrieval and opt-in embedding retrieval", async () => {
    addFact("char-a", "Owns a brass compass for night sailing");
    const other = addFact("char-a", "Hates loud taverns");
    setFactPinned(other.id, true);
    const hits = retrieveRelevantFacts("brass compass sailing", listFacts("char-a"));
    expect(hits[0].text).toContain("compass");

    const embedder = vi.fn(async () => [
      [1, 0],
      [0.2, 0.9],
      [0.98, 0.05],
    ]);
    const noneHits = await retrieveFactsWithEmbeddings({
      query: "brass compass",
      facts: listFacts("char-a"),
      embeddingsMode: "none",
      embedder,
    });
    expect(embedder).not.toHaveBeenCalled();
    expect(noneHits[0].text).toContain("compass");

    const embHits = await retrieveFactsWithEmbeddings({
      query: "taverns",
      facts: listFacts("char-a"),
      embeddingsMode: "local",
      embedder,
    });
    expect(embedder).toHaveBeenCalledOnce();
    expect(embHits[0].text).toContain("taverns");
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

  it("sad: disabled auto-summarize fires zero network calls for summary or fact extraction", async () => {
    const spy = vi.fn(async () => new Response("{}"));
    vi.stubGlobal("fetch", spy);
    expect(
      await requestProviderSummary({
        config: { ...BASE_CONFIG, autoSummarize: false },
        characterName: "Kestrel",
        overflowText: "Some long history",
      }),
    ).toBeNull();
    const ext = await extractDurableFacts({
      config: { ...BASE_CONFIG, autoSummarize: false },
      characterName: "Kestrel",
      overflowText: "User loves herbal tea.",
    });
    expect(ext.skipped).toBe(true);
    expect(ext.facts).toEqual([]);
    expect(spy).not.toHaveBeenCalled();
  });

  it("happy: enabled auto-summarize runs summary rollup + durable fact extraction", async () => {
    const spy = vi.fn(async () =>
      new Response(
        JSON.stringify({
          choices: [{ message: { content: "- User prefers jasmine tea." } }],
        }),
      ),
    );
    vi.stubGlobal("fetch", spy);
    const history: LocalMessage[] = Array.from({ length: 65 }, (_, i) => ({
      id: `m-${i}`,
      role: i % 2 === 0 ? "user" : "assistant",
      parts: [{ kind: "text", text: `Turn ${i} jasmine tea` }],
      createdAt: `2026-12-07T00:00:${String(i).padStart(2, "0")}Z`,
    }));
    const res = await persistRollingSummary({
      character: CHAR,
      finalHistory: history,
      provider: {
        ...BASE_CONFIG,
        autoSummarize: true,
        summarizerModel: "openai/gpt-4o-mini",
      },
    });
    expect(res.ok).toBe(true);
    expect(res.extractedCount).toBe(1);
    expect(listFacts("char-a").map((f) => f.text)).toContain(
      "User prefers jasmine tea.",
    );
  });

  it("bad: provider failure returns error with exponential backoff", async () => {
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
    const stored = JSON.parse(
      window.localStorage.getItem("uwuchat_local_v1_summarizer_backoff") ?? "{}",
    ) as { failures?: number; until?: number };
    expect(stored.failures).toBe(1);
    expect(stored.until).toBeGreaterThan(Date.now());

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
