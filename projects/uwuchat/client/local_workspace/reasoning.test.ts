// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { buildChatMessages } from "./chatPayload";
import { streamDirectChat } from "./directChatClient";
import {
  createReasoningStreamParser,
  parseDeltaChunk,
  splitReasoningContent,
} from "./reasoning";
import type { LocalCharacter, LocalProviderConfig, MessageUsage } from "./types";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("reasoning streams", () => {
  it("happy: parses reasoning_content deltas and usage", () => {
    const line =
      'data: {"choices":[{"delta":{"reasoning_content":"plan","content":"hi"}}],"usage":{"prompt_tokens":12,"completion_tokens":5}}';
    const parsed = parseDeltaChunk(line);
    expect(parsed.reasoning).toBe("plan");
    expect(parsed.text).toBe("hi");
    expect(parsed.usage).toEqual({ promptTokens: 12, completionTokens: 5 });
  });

  it("happy: splits inline <think> blocks and multi-chunk split tags", () => {
    const out = splitReasoningContent("<think>draft</think>final");
    expect(out.reasoning).toBe("draft");
    expect(out.clean).toBe("final");

    const parser = createReasoningStreamParser();
    const emitted: string[] = [];
    for (const piece of ["Hi <thi", "nk>sec", "ret</th", "ink> world"]) {
      const snap = parser.push({ text: piece });
      emitted.push(snap.content);
    }
    expect(emitted.every((c) => !c.includes("<think") && !c.includes("secret"))).toBe(true);
    expect(parser.flush()).toEqual({ content: "Hi  world", reasoning: "secret" });
  });

  it("happy: streamDirectChat parses split SSE <think> and invokes onUsage", async () => {
    const sseChunks = [
      'data: {"choices":[{"delta":{"content":"<thi"}}]}\n\n',
      'data: {"choices":[{"delta":{"content":"nk>plan"}}]}\n\n',
      'data: {"choices":[{"delta":{"content":"</th"}}]}\n\n',
      'data: {"choices":[{"delta":{"content":"ink>Hello!"}}],"usage":{"prompt_tokens":10,"completion_tokens":4}}\n\n',
      "data: [DONE]\n\n",
    ];
    const stream = new ReadableStream<Uint8Array>({
      start(ctrl) {
        const enc = new TextEncoder();
        for (const c of sseChunks) ctrl.enqueue(enc.encode(c));
        ctrl.close();
      },
    });
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(stream, { status: 200, headers: { "content-type": "text/event-stream" } })),
    );
    const tokens: string[] = [];
    const reasons: string[] = [];
    const usages: MessageUsage[] = [];
    const config: LocalProviderConfig = {
      kind: "ollama",
      baseUrl: "http://127.0.0.1:11434/v1",
      model: "llama3.2",
      apiKey: "",
      sessionOnlyKey: false,
    };
    const char: LocalCharacter = {
      id: "c1",
      name: "UwU",
      tagline: "",
      systemPrompt: "",
      greeting: "",
      accent: "#38bdf8",
      temperature: 0.7,
      createdAt: "2026-01-01T00:00:00Z",
    };
    const result = await streamDirectChat({
      config,
      character: char,
      history: [],
      onToken: (t) => tokens.push(t),
      onReasoning: (r) => reasons.push(r),
      onUsage: (u) => usages.push(u),
    });
    expect(result).toBe("Hello!");
    expect(tokens.every((t) => !t.includes("<think") && !t.includes("plan"))).toBe(true);
    expect(reasons[reasons.length - 1]).toBe("plan");
    expect(usages).toEqual([{ promptTokens: 10, completionTokens: 4 }]);
  });

  it("sad: unclosed <think> during abort renders cleanly", () => {
    const out = splitReasoningContent("partial<think>half thought");
    expect(out.clean).toBe("partial");
    expect(out.reasoning).toBe("half thought");
  });

  it("bad: malformed SSE never throws", () => {
    expect(parseDeltaChunk("data: {oops")).toEqual({
      text: "",
      reasoning: "",
      done: false,
    });
    expect(parseDeltaChunk("keepalive")).toEqual({
      text: "",
      reasoning: "",
      done: false,
    });
  });
});

describe("vision payload gating & deleted message filter", () => {
  const history = [
    {
      id: "u1",
      role: "user" as const,
      createdAt: "2026-01-01T00:00:00Z",
      parts: [{ kind: "image", blobId: "b1", mime: "image/png" } as const],
    },
    {
      id: "u2",
      role: "user" as const,
      createdAt: "2026-01-01T00:01:00Z",
      deletedAt: "2026-01-01T00:02:00Z",
      parts: [{ kind: "text", text: "secret deleted msg" } as const],
    },
  ];
  const images = [{ blobId: "b1", dataUrl: "data:image/png;base64,xx", mime: "image/png" }];

  it("happy: sends multimodal parts when vision-capable and excludes deleted messages", () => {
    const msgs = buildChatMessages("", "", history, images, true, false);
    expect(msgs.length).toBe(1);
    const last = msgs[0] as { content: unknown };
    expect(Array.isArray(last.content)).toBe(true);
  });

  it("sad: airunner stays text-only (legacy_openai_compat stringifies arrays)", () => {
    const msgs = buildChatMessages("", "", history, images, true, true);
    const last = msgs[msgs.length - 1] as { content: unknown };
    expect(typeof last.content).toBe("string");
  });

  it("bad: hostile blob ids never match image store", () => {
    const msgs = buildChatMessages(
      "",
      "",
      [{ ...history[0], parts: [{ kind: "image", blobId: "__proto__", mime: "image/png" } as const] }],
      images,
      true,
      false,
    );
    const last = msgs[msgs.length - 1] as { content: unknown };
    expect(typeof last.content).toBe("string");
  });
});
