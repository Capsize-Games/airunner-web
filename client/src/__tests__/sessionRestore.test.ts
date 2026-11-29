/**
 * sessionRestore tests — refresh fallback on reload.
 *
 * Mutation test: remove the refresh fallback in sessionRestore.ts
 * (throw immediately when getMe fails) → the refresh test FAILS.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";

beforeEach(() => {
  vi.resetModules();
  vi.unstubAllGlobals();
});

function mockFetch(
  impl: (url: string) => Promise<{ ok: boolean; json: () => unknown }>,
) {
  global.fetch = vi.fn((url: string) =>
    impl(url),
  ) as unknown as typeof fetch;
}

describe("restoreSession", () => {
  it("returns immediately when the access token is valid", async () => {
    mockFetch(async (url) => {
      if (url.endsWith("/api/v1/auth/me")) {
        return {
          ok: true,
          json: async () => ({ id: 1, email: "a@b.c", username: "u" }),
        };
      }
      throw new Error(`unexpected fetch ${url}`);
    });
    const { restoreSession } = await import(
      "../../../extensions/auth/client/sessionRestore"
    );
    const result = await restoreSession("good-access", "refresh");
    expect(result.accessToken).toBe("good-access");
    expect(result.profile.id).toBe(1);
    expect(global.fetch).toHaveBeenCalledTimes(1);
  });

  it("falls back to refresh when the access token expired", async () => {
    mockFetch(async (url) => {
      if (url.endsWith("/api/v1/auth/me")) {
        const call = (global.fetch as ReturnType<typeof vi.fn>).mock
          .calls.length;
        // First /me fails (expired access), second succeeds.
        if (call === 1) {
          return { ok: false, json: async () => ({}) };
        }
        return {
          ok: true,
          json: async () => ({ id: 1, email: "a@b.c", username: "u" }),
        };
      }
      if (url.endsWith("/api/v1/auth/refresh")) {
        return {
          ok: true,
          json: async () => ({ access_token: "new-access" }),
        };
      }
      throw new Error(`unexpected fetch ${url}`);
    });
    const { restoreSession } = await import(
      "../../../extensions/auth/client/sessionRestore"
    );
    const result = await restoreSession("expired-access", "good-refresh");
    expect(result.accessToken).toBe("new-access");
    expect(result.profile.id).toBe(1);
  });

  it("throws when both tokens are missing", async () => {
    const { restoreSession } = await import(
      "../../../extensions/auth/client/sessionRestore"
    );
    await expect(restoreSession(null, null)).rejects.toThrow();
  });

  it("throws when refresh also fails", async () => {
    mockFetch(async () => ({ ok: false, json: async () => ({}) }));
    const { restoreSession } = await import(
      "../../../extensions/auth/client/sessionRestore"
    );
    await expect(
      restoreSession("expired-access", "bad-refresh"),
    ).rejects.toThrow();
  });
});
