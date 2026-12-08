// @vitest-environment jsdom
import { describe, expect, it } from "vitest";
import { buildChatMessages } from "./chatPayload";
import { parseDeltaChunk, splitReasoningContent } from "./reasoning";

describe("reasoning streams", () => {
  it("happy: parses reasoning_content deltas", () => {
    const line =
      'data: {"choices":[{"delta":{"reasoning_content":"plan","content":"hi"}}]}';
    const parsed = parseDeltaChunk(line);
    expect(parsed.reasoning).toBe("plan");
    expect(parsed.text).toBe("hi");
  });

  it("happy: splits inline <think> blocks", () => {
    const out = splitReasoningContent("<think>draft</think>final");
    expect(out.reasoning).toBe("draft");
    expect(out.clean).toBe("final");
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

describe("vision payload gating", () => {
  const history = [
    {
      id: "u1",
      role: "user" as const,
      content: "look",
      createdAt: "2026-01-01T00:00:00Z",
      parts: [{ kind: "image", blobId: "b1", mime: "image/png" } as const],
    },
  ];
  const images = [{ blobId: "b1", dataUrl: "data:image/png;base64,xx", mime: "image/png" }];

  it("happy: sends multimodal parts when vision-capable", () => {
    const msgs = buildChatMessages("", "", history, images, true, false);
    const last = msgs[msgs.length - 1] as { content: unknown };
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
