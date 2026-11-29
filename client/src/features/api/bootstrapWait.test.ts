/**
 * bootstrapWait tests — timeout fallback for roster loading.
 *
 * Mutation test: remove the timeout race in bootstrapWait.ts
 * (await waitForBootstrap() directly) → the timeout test FAILS.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";

beforeEach(() => {
  vi.resetModules();
});

describe("waitForBootstrapWithTimeout", () => {
  it("resolves with the payload when bootstrap arrives fast", async () => {
    vi.doMock("./WsApiClient", () => ({
      waitForBootstrap: vi.fn(async () => ({ chatbots: [{ id: 1 }] })),
    }));
    const { waitForBootstrapWithTimeout } = await import(
      "./bootstrapWait"
    );
    const payload = await waitForBootstrapWithTimeout(5000);
    expect(payload).toEqual({ chatbots: [{ id: 1 }] });
  });

  it("rejects after the timeout when bootstrap never arrives", async () => {
    vi.doMock("./WsApiClient", () => ({
      waitForBootstrap: vi.fn(
        () => new Promise<Record<string, unknown>>(() => {}),
      ),
    }));
    const { waitForBootstrapWithTimeout } = await import(
      "./bootstrapWait"
    );
    await expect(waitForBootstrapWithTimeout(20)).rejects.toThrow(
      "bootstrap timeout",
    );
  });
});
