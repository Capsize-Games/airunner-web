import { describe, expect, it } from "vitest";
import { uuidv4 } from "./uuid";

const V4_RE =
  /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;

describe("uuidv4", () => {
  it("produces valid v4 UUIDs", () => {
    for (let i = 0; i < 50; i += 1) {
      expect(uuidv4()).toMatch(V4_RE);
    }
  });

  it("produces unique IDs", () => {
    const seen = new Set<string>();
    for (let i = 0; i < 1000; i += 1) {
      seen.add(uuidv4());
    }
    expect(seen.size).toBe(1000);
  });

  it("falls back safely without WebCrypto (plain-HTTP / old Safari)", () => {
    const realCrypto = globalThis.crypto;
    Object.defineProperty(globalThis, "crypto", {
      value: undefined,
      configurable: true,
    });
    try {
      expect(uuidv4()).toMatch(V4_RE);
    } finally {
      Object.defineProperty(globalThis, "crypto", {
        value: realCrypto,
        configurable: true,
      });
    }
  });
});
