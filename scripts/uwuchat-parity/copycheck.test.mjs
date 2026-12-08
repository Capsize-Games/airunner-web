import { describe, expect, test } from "vitest";
import { CLAIMS, evaluateClaims } from "./copycheck.mjs";

function allPass() {
  return {
    "attachment-vision/ollama": "pass",
    "attachment-vision/openrouter": "pass",
    "egress-inventory": "pass",
    "export-import-merge/client": "pass",
    "send-stream/airunner": "pass",
    "send-stream/ollama": "pass",
    "send-stream/openrouter": "pass",
  };
}

describe("copycheck happy", () => {
  test("every claim green when every row passes", () => {
    const r = evaluateClaims(CLAIMS, allPass());
    expect(r.violations).toEqual([]);
    expect(r.unknown).toEqual([]);
  });
});

describe("copycheck sad", () => {
  test("not-run row makes its claims violations", () => {
    const r = evaluateClaims(CLAIMS, { ...allPass(), "send-stream/ollama": "not-run" });
    expect(r.unknown).toEqual([]);
    expect(r.violations).toContain("ollama-support: send-stream/ollama is not-run");
  });

  test("failed row makes its claims violations", () => {
    const r = evaluateClaims(CLAIMS, { ...allPass(), "send-stream/openrouter": "fail" });
    expect(r.violations).toContain("browser-byok-chat: send-stream/openrouter is fail");
  });
});

describe("copycheck bad", () => {
  test("claim on an unknown row is a wiring error", () => {
    const r = evaluateClaims([{ id: "x", needs: ["nope/row"] }], allPass());
    expect(r.unknown).toHaveLength(1);
    expect(r.violations).toEqual([]);
  });

  test("empty claim list is clean", () => {
    expect(evaluateClaims([], {})).toEqual({ unknown: [], violations: [] });
  });
});
