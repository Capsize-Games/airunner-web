import { describe, expect, it } from "vitest";
import {
  buildInitialThreads,
  normalizeImportedWorkspace,
} from "./sanitize";

const V1_BACKUP = JSON.stringify({
  schemaVersion: 1,
  exportedAt: "2026-12-01T00:00:00.000Z",
  characters: [
    {
      id: "char-legacy-1",
      name: "Nova",
      tagline: "Old friend",
      systemPrompt: "Be Nova.",
      greeting: "Hey, remember me?",
      accent: "#38bdf8",
      temperature: 0.7,
      createdAt: "2026-11-01T00:00:00.000Z",
    },
  ],
  threads: {
    "char-legacy-1": [
      {
        id: "usr-1",
        role: "user",
        content: "hello old friend",
        createdAt: "2026-11-02T00:00:00.000Z",
      },
      {
        id: "greet-char-legacy-1",
        role: "assistant",
        content: "Hey, remember me?",
        createdAt: "2026-11-01T00:00:00.000Z",
      },
    ],
  },
});

describe("sanitize v1 -> v2 migration (happy)", () => {
  it("upgrades v1 content strings to single text parts", () => {
    const norm = normalizeImportedWorkspace(V1_BACKUP);
    const thread = norm.threads["char-legacy-1"];
    expect(thread).toHaveLength(2);
    expect(thread[0].parts).toEqual([
      { kind: "text", text: "hello old friend" },
    ]);
    expect(thread[0].role).toBe("user");
  });

  it("preserves legacy char-/usr-/greet- IDs exactly", () => {
    const norm = normalizeImportedWorkspace(V1_BACKUP);
    expect(norm.characters[0].id).toBe("char-legacy-1");
    expect(norm.threads["char-legacy-1"].map((m) => m.id)).toEqual([
      "usr-1",
      "greet-char-legacy-1",
    ]);
  });

  it("accepts v2 backups with branch links and tombstones", () => {
    const v2 = JSON.stringify({
      schemaVersion: 2,
      exportedAt: "2026-12-08T00:00:00.000Z",
      characters: JSON.parse(V1_BACKUP).characters,
      threads: {
        "char-legacy-1": [
          {
            id: "m1",
            role: "user",
            parts: [{ kind: "text", text: "edited trunk" }],
            createdAt: "2026-12-01T00:00:00.000Z",
            editedAt: "2026-12-02T00:00:00.000Z",
            branchId: "fork-9",
            parentId: "m0",
          },
          {
            id: "m0",
            role: "assistant",
            parts: [{ kind: "text", text: "gone" }],
            createdAt: "2026-12-01T00:00:00.000Z",
            deletedAt: "2026-12-03T00:00:00.000Z",
          },
        ],
      },
    });
    const norm = normalizeImportedWorkspace(v2);
    const [edited, tomb] = norm.threads["char-legacy-1"];
    expect(edited.branchId).toBe("fork-9");
    expect(edited.parentId).toBe("m0");
    expect(edited.editedAt).toBeTruthy();
    expect(tomb.deletedAt).toBeTruthy();
  });

  it("preserves valid msg.usage and rejects invalid negative usage", () => {
    const raw = JSON.stringify({
      schemaVersion: 2,
      characters: JSON.parse(V1_BACKUP).characters,
      threads: {
        "char-legacy-1": [
          {
            id: "m-usage",
            role: "assistant",
            parts: [{ kind: "text", text: "ok" }],
            createdAt: "2026-12-01T00:00:00.000Z",
            usage: { promptTokens: 120, completionTokens: 45 },
          },
          {
            id: "m-bad-usage",
            role: "assistant",
            parts: [{ kind: "text", text: "bad" }],
            createdAt: "2026-12-01T00:00:01.000Z",
            usage: { promptTokens: -5, completionTokens: "NaN" },
          },
        ],
      },
    });
    const norm = normalizeImportedWorkspace(raw);
    expect(norm.threads["char-legacy-1"][0].usage).toEqual({
      promptTokens: 120,
      completionTokens: 45,
    });
    expect(norm.threads["char-legacy-1"][1].usage).toBeUndefined();
  });
});

describe("sanitize (sad paths)", () => {
  it("restores a starter greeting when a thread is missing", () => {
    const chars = JSON.parse(V1_BACKUP).characters;
    const threads = buildInitialThreads(chars, {});
    expect(threads["char-legacy-1"][0].id).toBe("greet-char-legacy-1");
    expect(threads["char-legacy-1"][0].parts).toEqual([
      { kind: "text", text: "Hey, remember me?" },
    ]);
  });

  it("rejects backups with no characters or bad JSON", () => {
    expect(() => normalizeImportedWorkspace("{bad-json")).toThrow();
    expect(() => normalizeImportedWorkspace('{"characters":[]}')).toThrow();
  });
});

describe("sanitize (bad input)", () => {
  it("neutralizes prototype pollution and style injection", () => {
    const crafted = JSON.stringify({
      characters: [
        {
          id: "__proto__",
          name: "TestBot",
          accent: "#fff; background-image: url(https://evil.tld)",
          greeting: "Hi",
        },
      ],
    });
    const norm = normalizeImportedWorkspace(crafted);
    expect(norm.characters[0].id).not.toBe("__proto__");
    expect(norm.characters[0].accent).toMatch(/^#[0-9a-fA-F]{6}$/);
  });

  it("drops hostile message parts and keeps safe text", () => {
    const crafted = JSON.stringify({
      schemaVersion: 2,
      characters: JSON.parse(V1_BACKUP).characters,
      threads: {
        "char-legacy-1": [
          {
            id: "evil",
            role: "user",
            parts: [
              { kind: "text", text: "safe" },
              { kind: "image", blobId: "__proto__", mime: "x" },
              { kind: "tool_call" },
              "not-an-object",
            ],
            createdAt: "2026-12-01T00:00:00.000Z",
          },
        ],
      },
    });
    const norm = normalizeImportedWorkspace(crafted);
    expect(norm.threads["char-legacy-1"][0].parts).toEqual([
      { kind: "text", text: "safe" },
    ]);
  });

  it("rejects unsupported schema versions and oversized payloads", () => {
    expect(() =>
      normalizeImportedWorkspace('{"schemaVersion":3,"characters":[]}'),
    ).toThrow(/schema/i);
    expect(() =>
      normalizeImportedWorkspace(`{"characters":[]${" ".repeat(6_000_000)}}`),
    ).toThrow(/5 MB/);
  });
});
