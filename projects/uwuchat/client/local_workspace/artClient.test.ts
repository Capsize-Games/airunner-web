// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  cancelArtJob,
  fetchArtResult,
  generateArtImage,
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
  it("happy: lists models, starts a job, and generates with onJobId/onProgress", async () => {
    let polls = 0;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (url.endsWith("/api/v1/art/models")) {
          return new Response(JSON.stringify({ data: [{ id: "zimage" }] }), {
            status: 200,
          });
        }
        if (url.endsWith("/api/v1/art/generate")) {
          return new Response(JSON.stringify({ job_id: "job-42" }), {
            status: 200,
          });
        }
        if (url.includes("/status/job-42")) {
          polls += 1;
          return new Response(
            JSON.stringify({
              status: polls >= 1 ? "succeeded" : "running",
              progress: 1,
            }),
            { status: 200 },
          );
        }
        if (url.includes("/result/job-42")) {
          return new Response(new Blob(["png"], { type: "image/png" }), {
            status: 200,
          });
        }
        return new Response("{}", { status: 404 });
      }),
    );
    expect(await listArtModels("http://127.0.0.1:8080", "tok")).toEqual([
      "zimage",
    ]);
    expect(
      await startArtJob("http://127.0.0.1:8080", "tok", "a test", "zimage"),
    ).toBe("job-42");

    const seenIds: string[] = [];
    const seenProgress: number[] = [];
    const res = await generateArtImage({
      origin: "http://127.0.0.1:8080",
      token: "tok",
      prompt: "a test",
      model: "zimage",
      onJobId: (id) => seenIds.push(id),
      onProgress: (p) => seenProgress.push(p),
    });
    expect(seenIds).toEqual(["job-42"]);
    expect(seenProgress).toEqual([1]);
    expect(res.jobId).toBe("job-42");
    expect(res.blob.size).toBeGreaterThan(0);
  });

  it("sad: polls to success, cancels via DELETE on abort with real jobId", async () => {
    let calls = 0;
    const cancelCalls: string[] = [];
    const ctrl = new AbortController();
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        if (url.endsWith("/api/v1/art/generate")) {
          return new Response(JSON.stringify({ job_id: "job-abort" }), {
            status: 200,
          });
        }
        if (url.includes("/status/job-abort")) {
          ctrl.abort();
          return new Response(JSON.stringify({ status: "running", progress: 0.2 }), {
            status: 200,
          });
        }
        if (url.includes("/cancel/job-abort") && init?.method === "DELETE") {
          cancelCalls.push(url);
          return new Response("{}", { status: 200 });
        }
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
    const blob = await fetchArtResult("http://127.0.0.1:8080", "tok", "job-1");
    expect(blob.size).toBeGreaterThan(0);
    await cancelArtJob("http://127.0.0.1:8080", "tok", "job-1");

    await expect(
      generateArtImage({
        origin: "http://127.0.0.1:8080",
        token: "tok",
        prompt: "a test",
        model: "zimage",
        signal: ctrl.signal,
      }),
    ).rejects.toThrow(/stopped/);
    expect(cancelCalls.length).toBe(1);
    expect(cancelCalls[0]).toContain("/api/v1/art/cancel/job-abort");
  });

  it("bad: rejects public URLs and surfaces HTTP errors", async () => {
    mockFetchOnce(() => new Response("nope", { status: 500 }));
    await expect(
      listArtModels("http://127.0.0.1:8080", "tok"),
    ).rejects.toThrow(/500/);
    await expect(
      listArtModels("https://evil.example.com", "tok"),
    ).rejects.toThrow(/loopback/);
  });

  it("parses airunnerdesktop LocalArtModelsResponse (models array) and filters empty entries", async () => {
    mockFetchOnce(
      () =>
        new Response(
          JSON.stringify({
            base_dir: "/models",
            models: [
              { id: "m1", name: "SDXL", path: "/models/sdxl" },
              { id: "m2", name: "Flux" },
              { name: "OnlyName" },
              { id: "", name: "", path: "" },
            ],
          }),
          { status: 200 },
        ),
    );
    expect(await listArtModels("http://127.0.0.1:8080", "tok")).toEqual([
      "/models/sdxl",
      "m2",
      "OnlyName",
    ]);

    mockFetchOnce(() => new Response(JSON.stringify({ models: [] }), { status: 200 }));
    expect(await listArtModels("http://127.0.0.1:8080", "tok")).toEqual([]);
  });
});
