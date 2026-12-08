import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, test } from "vitest";
import {
  collectLeafKeys,
  evaluateEgress,
  evaluateLocale,
  evaluateSafari,
  hasLookbehind,
  stripComments,
} from "./gates.mjs";

const here = dirname(fileURLToPath(import.meta.url));

describe("egress happy", () => {
  test("inventoried hosts pass", () => {
    const r = evaluateEgress(["https://openrouter.ai/api/v1", "http://127.0.0.1:8080/v1"]);
    expect(r.status).toBe("pass");
  });

  test("duplicate and empty entries are ignored", () => {
    const r = evaluateEgress(["https://openrouter.ai/a", "https://openrouter.ai/b", ""]);
    expect(r.status).toBe("pass");
    expect(r.detail).toContain("1 host");
  });

  test("inventoried www subdomain passes", () => {
    const r = evaluateEgress(["https://www.iasp.info/resources/Crisis_Centres/"]);
    expect(r.status).toBe("pass");
  });

  test("github.com/Capsize-Games org path passes", () => {
    const r = evaluateEgress([
      "https://github.com/Capsize-Games/uwuchat-oss",
      "https://github.com/Capsize-Games",
    ]);
    expect(r.status).toBe("pass");
  });

  test("stripComments removes comment URLs but keeps string URLs", () => {
    const src = [
      "// https://vite.dev/config/",
      "/* https://www.nodc.noaa.gov/data */",
      'const u = "https://openrouter.ai/api/v1";',
    ].join("\n");
    const stripped = stripComments(src);
    expect(stripped).not.toContain("vite.dev");
    expect(stripped).not.toContain("nodc.noaa.gov");
    expect(stripped).toContain("https://openrouter.ai/api/v1");
  });
});

describe("egress sad/bad", () => {
  test("unknown analytics host fails loudly", () => {
    const r = evaluateEgress(["https://tracker.example.com/pixel"]);
    expect(r.status).toBe("fail");
    expect(r.detail).toContain("tracker.example.com");
  });

  test("non-Capsize github path fails", () => {
    const r = evaluateEgress(["https://github.com/someone-else/repo"]);
    expect(r.status).toBe("fail");
    expect(r.detail).toContain("github.com/someone-else/repo");
  });

  test("bare github.com without Capsize-Games fails", () => {
    const r = evaluateEgress(["https://github.com"]);
    expect(r.status).toBe("fail");
    expect(r.detail).toContain("github.com");
  });

  test("subdomain lookalike needs its own entry", () => {
    const r = evaluateEgress(["https://openrouter.ai.evil.example/x"]);
    expect(r.status).toBe("fail");
    expect(r.detail).toContain("openrouter.ai.evil.example");
  });

  test("doc-text fragments without alphanumerics are ignored", () => {
    const r = evaluateEgress(["https://."]);
    expect(r.status).toBe("pass");
    expect(r.detail).toContain("0 host");
  });

  test("host match is case-insensitive", () => {
    const r = evaluateEgress(["https://OPENROUTER.AI/api/v1"]);
    expect(r.status).toBe("pass");
  });
});

describe("locale happy", () => {
  test("complete locale passes", () => {
    const r = evaluateLocale("de", { a: { b: "x" }, arr: ["y"] }, ["a", "a.b", "arr"]);
    expect(r.status).toBe("pass");
  });

  test("leaf collector covers nested keys", () => {
    expect(collectLeafKeys({ a: { b: "x" } })).toContain("a.b");
  });
});

describe("locale sad/bad", () => {
  test("missing key fails with names", () => {
    const r = evaluateLocale("de", { a: {} }, ["a.b", "a.c"]);
    expect(r.status).toBe("fail");
    expect(r.detail).toContain("a.b");
  });

  test("empty translation counts as missing", () => {
    const r = evaluateLocale("de", { a: "   " }, ["a"]);
    expect(r.status).toBe("fail");
  });

  test("empty array or array with blank entry fails", () => {
    expect(evaluateLocale("de", { a: [] }, ["a"]).status).toBe("fail");
    expect(evaluateLocale("de", { a: ["ok", "  "] }, ["a"]).status).toBe("fail");
  });
});

describe("safari happy", () => {
  test("pinned targets with no lookbehind pass", () => {
    const r = evaluateSafari([{ hasSafariTarget: true, name: "c" }], []);
    expect(r.status).toBe("pass");
  });

  test("lookbehind detector is quiet on plain regex, runtime RegExp feature probes, and gates.mjs itself", () => {
    expect(hasLookbehind("const re = /ab+c/;")).toBe(false);
    expect(hasLookbehind('try { new RegExp("(?<=a)b"); } catch {}')).toBe(false);
    const gatesSrc = readFileSync(join(here, "gates.mjs"), "utf8");
    expect(hasLookbehind(gatesSrc)).toBe(false);
  });
});

describe("safari sad/bad", () => {
  test("missing safari target fails", () => {
    const r = evaluateSafari([{ hasSafariTarget: false, name: "standalone" }], []);
    expect(r.status).toBe("fail");
    expect(r.detail).toContain("standalone");
  });

  test("lookbehind literal is caught", () => {
    expect(hasLookbehind("const re = /x(?<=y)z/;")).toBe(true);
    const r = evaluateSafari([{ hasSafariTarget: true, name: "c" }], ["src/a.ts"]);
    expect(r.status).toBe("fail");
  });
});
