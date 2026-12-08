// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  cancelArtJob,
  fetchArtResult,
  listArtModels,
  pollArtJob,
  startArtJob,
} from "./artClient";

function mockFetchOnce(handler: (url: string) => Response): void {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => handler(url)),
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("art job client (Capsize-Games/airunner /api/v1/art/*)", () => {
  it("happy: lists models and starts a job", async () => {
    mockFetchOnce((url) =>
      url.endsWith("/api/v1/art/models")
        ? new Response(JSON.stringify({ data: [{ id: "zimage" }] }), {
            status: 200,
          })
        : new Response(JSON.stringify({ job_id: "job-1" }), { status: 200 }),
    );
    expect(await listArtModels("http://127.0.0.1:8080", "tok")).toEqual([
      "zimage",
    ]);
    expect(
      await startArtJob("http://127.0.0.1:8080", "tok", "a test", "zimage"),
    ).toBe("job-1");
  });

  it("sad: polls to success and cancels", async () => {
    let calls = 0;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        if (url.includes("/status/")) {
          calls += 1;
          return new Response(
            JSON.stringify({ status: calls >= 2 ? "succeeded" : "running" }),
            { status: 200 },
          );
        }
        if (url.includes("/result/")) {
          return new Response(new Blob(["png"], { type: "image/png" }), {
            status: 200,
          });
        }
        return new Response("{}", {
          status: init?.method === "DELETE" ? 200 : 500,
        });
      }),
    );
    await pollArtJob("http://127.0.0.1:8080", "tok", "job-1");
    const blob = await fetchArtResult(
      "http://127.0.0.1:8080",
      "tok",
      "job-1",
    );
    expect(blob.size).toBeGreaterThan(0);
    await cancelArtJob("http://127.0.0.1:8080", "tok", "job-1");
  });

  it("bad: rejects public URLs and surfaces HTTP errors", async () => {
    mockFetchOnce(
      () => new Response("nope", { status: 500 }),
    );
    await expect(
      listArtModels("http://127.0.0.1:8080", "tok"),
    ).rejects.toThrow(/500/);
    await expect(
      listArtModels("https://evil.example.com", "tok"),
    ).rejects.toThrow(/loopback/);
  });
});
