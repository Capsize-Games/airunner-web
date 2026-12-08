import { describe, expect, test } from "vitest";
import { ROW_DEFS, evaluateRows, renderMarkdown, summarize } from "./matrix.mjs";

function fullPass() {
  return ROW_DEFS.map((d) => ({ key: d.key, status: "pass", detail: "ok evidence" }));
}

describe("evaluateRows happy", () => {
  test("all passing outcomes keep every row green", () => {
    const rows = evaluateRows(fullPass());
    expect(rows).toHaveLength(ROW_DEFS.length);
    expect(summarize(rows)).toEqual({ fail: 0, "not-run": 0, pass: ROW_DEFS.length });
  });

  test("markdown carries both tables and totals", () => {
    const md = renderMarkdown(evaluateRows(fullPass()), { commit: "abc", stamp: "t" });
    expect(md).toContain("| Capability | OpenRouter BYOK | AIRunner Local | Ollama |");
    expect(md).toContain("| Server capability | Row | Result |");
    expect(md).toContain("Totals: " + ROW_DEFS.length + " pass, 0 fail, 0 not-run.");
  });

  test("pipe characters in details are escaped", () => {
    const outcomes = fullPass().map((o) => ({ ...o, detail: "a|b" }));
    const md = renderMarkdown(evaluateRows(outcomes), { commit: "x", stamp: "y" });
    expect(md).toContain("a\\|b");
  });
});

describe("evaluateRows sad", () => {
  test("missing outcomes default to not-run", () => {
    const rows = evaluateRows([]);
    expect(rows.every((r) => r.status === "not-run")).toBe(true);
  });

  test("mixed statuses summarize correctly", () => {
    const outcomes = [
      { detail: "up", key: "send-stream/airunner", status: "pass" },
      { detail: "down: refused", key: "send-stream/ollama", status: "fail" },
    ];
    const counts = summarize(evaluateRows(outcomes));
    expect(counts.pass).toBe(1);
    expect(counts.fail).toBe(1);
    expect(counts["not-run"]).toBe(ROW_DEFS.length - 2);
  });
});

describe("evaluateRows bad", () => {
  test("unknown row key throws", () => {
    expect(() => evaluateRows([{ detail: "x", key: "nope/nowhere", status: "pass" }])).toThrow();
  });

  test("bad status throws", () => {
    expect(() => evaluateRows([{ detail: "x", key: "send-stream/airunner", status: "green" }])).toThrow();
  });

  test("empty detail throws", () => {
    expect(() => evaluateRows([{ detail: "  ", key: "send-stream/airunner", status: "pass" }])).toThrow();
  });

  test("duplicate outcome throws", () => {
    const one = { detail: "x", key: "send-stream/airunner", status: "pass" };
    expect(() => evaluateRows([one, { ...one }])).toThrow();
  });

  test("non-array input throws", () => {
    expect(() => evaluateRows(null)).toThrow();
  });
});
