import { afterEach, describe, expect, test, vi } from "vitest";
import {
  probeArtModels,
  probeChatModels,
  probeDekUnlockRecovery,
  probeDeltaSync,
  probeOllamaTags,
  probeVoiceModels,
} from "./probes.mjs";

function jsonResp(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("probes truthfulness", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  test("send-stream: GET /models reachability alone returns not-run, never pass", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => jsonResp({ data: [{ id: "m1" }] })));
    const r = await probeChatModels("airunner", "http://127.0.0.1:8080/v1");
    expect(r.status).toBe("not-run");
    expect(r.detail).toContain("UWUCHAT_PARITY_RUN_INFERENCE=1");
  });

  test("send-stream: opt-in live SSE stream passes when tokens arrive", async () => {
    const fetchMock = vi.fn(async (url) => {
      if (String(url).endsWith("/models")) return jsonResp({ data: [{ id: "m1" }] });
      return new Response('data: {"choices":[{"delta":{"content":"ok"}}]}\n\ndata: [DONE]\n', {
        status: 200,
      });
    });
    vi.stubGlobal("fetch", fetchMock);
    const r = await probeChatModels("airunner", "http://127.0.0.1:8080/v1", {}, { runInference: true });
    expect(r.status).toBe("pass");
    expect(r.detail).toContain("m1");
  });

  test("send-stream: unreachable /models fails loudly", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => jsonResp({ error: "unauth" }, 401)));
    const r = await probeChatModels("airunner", "http://127.0.0.1:8080/v1");
    expect(r.status).toBe("fail");
    expect(r.detail).toContain("401");
  });

  test("send-stream: empty stream fails when inference enabled", async () => {
    const fetchMock = vi.fn(async (url) => {
      if (String(url).endsWith("/models")) return jsonResp({ data: [{ id: "m1" }] });
      return new Response("data: [DONE]\n", { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);
    const r = await probeChatModels("airunner", "http://127.0.0.1:8080/v1", {}, { runInference: true });
    expect(r.status).toBe("fail");
  });

  test("ollama: /api/tags reachability returns not-run; live stream passes", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => jsonResp({ models: [{ name: "qwen3" }] })));
    const reach = await probeOllamaTags("http://127.0.0.1:11434");
    expect(reach.status).toBe("not-run");
    expect(reach.detail).toContain("UWUCHAT_PARITY_RUN_INFERENCE=1");

    vi.stubGlobal(
      "fetch",
      vi.fn(async (url) => {
        if (String(url).endsWith("/api/tags")) return jsonResp({ models: [{ name: "qwen3" }] });
        return new Response('{"message":{"content":"ok"},"done":true}\n', { status: 200 });
      }),
    );
    const live = await probeOllamaTags("http://127.0.0.1:11434", { runInference: true });
    expect(live.status).toBe("pass");
  });

  test("image-generate: reachability returns not-run; live generate->result passes", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => jsonResp({ data: [{ id: "sdxl" }] })));
    const reach = await probeArtModels("http://127.0.0.1:8080");
    expect(reach.status).toBe("not-run");

    vi.stubGlobal(
      "fetch",
      vi.fn(async (url) => {
        const u = String(url);
        if (u.endsWith("/art/models")) return jsonResp({ data: [{ id: "sdxl" }] });
        if (u.endsWith("/art/generate")) return jsonResp({ job_id: "j1" });
        if (u.endsWith("/art/status/j1")) return jsonResp({ status: "completed" });
        if (u.endsWith("/art/result/j1")) return new Response(new Uint8Array([1, 2, 3, 4]), { status: 200 });
        return jsonResp({}, 404);
      }),
    );
    const live = await probeArtModels("http://127.0.0.1:8080", { runInference: true });
    expect(live.status).toBe("pass");
  });

  test("voice-roundtrip: reachability returns not-run; live tts->stt passes", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => jsonResp({ data: [{ id: "v1" }] })));
    const reach = await probeVoiceModels("http://127.0.0.1:8080");
    expect(reach.status).toBe("not-run");

    vi.stubGlobal(
      "fetch",
      vi.fn(async (url) => {
        const u = String(url);
        if (u.endsWith("/models")) return jsonResp({ data: [{ id: "v1" }] });
        if (u.endsWith("/tts/synthesize")) return new Response(new Uint8Array([8, 9]), { status: 200 });
        if (u.endsWith("/stt/transcribe")) return jsonResp({ text: "hello" });
        return jsonResp({}, 404);
      }),
    );
    const live = await probeVoiceModels("http://127.0.0.1:8080", { runInference: true });
    expect(live.status).toBe("pass");
  });

  test("delta-sync & dek-unlock: capabilities 200 alone returns not-run, never pass", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => jsonResp({ auth: true })));
    const sync = await probeDeltaSync("http://127.0.0.1:8188");
    const dek = await probeDekUnlockRecovery("http://127.0.0.1:8188");
    expect(sync.status).toBe("not-run");
    expect(sync.detail).toContain("requires live authenticated credentials / two-client harness");
    expect(dek.status).toBe("not-run");
    expect(dek.detail).toContain("requires live authenticated credentials / two-client harness");
  });

  test("delta-sync & dek-unlock: unreachable server fails; explicit harness passes", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => jsonResp({}, 503)));
    expect((await probeDeltaSync("http://127.0.0.1:8188")).status).toBe("fail");
    expect((await probeDekUnlockRecovery("http://127.0.0.1:8188")).status).toBe("fail");

    vi.stubGlobal("fetch", vi.fn(async () => jsonResp({ auth: true })));
    const syncPass = await probeDeltaSync("http://127.0.0.1:8188", {
      syncRunner: async () => ({ status: "pass", detail: "two-client sync verified" }),
    });
    const dekPass = await probeDekUnlockRecovery("http://127.0.0.1:8188", {
      unlockRunner: async () => ({ status: "pass", detail: "dek unlock verified" }),
    });
    expect(syncPass.status).toBe("pass");
    expect(dekPass.status).toBe("pass");
  });
});
