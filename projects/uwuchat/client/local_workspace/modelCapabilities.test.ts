// @vitest-environment jsdom
import { beforeEach, describe, expect, it, vi } from "vitest";
import { probeDirectProvider } from "./directChatClient";
import {
  fetchModelCapabilities,
  parseAirRunnerModels,
  parseOllamaShow,
  parseOpenRouterModels,
  resolveContextBudget,
} from "./modelCapabilities";
import type { LocalProviderConfig } from "./types";

const OPENROUTER_ENTRY = {
  data: [
    {
      id: "openai/gpt-4o-mini",
      context_length: 128000,
      architecture: { input_modalities: ["text", "image"] },
      supported_parameters: ["tools"],
      pricing: { prompt: 0.00000015, completion: 0.0000006 },
    },
    { id: "text-only-model", context_length: 8192 },
  ],
};

function openrouterConfig(): LocalProviderConfig {
  return {
    kind: "openrouter",
    baseUrl: "https://openrouter.ai/api/v1",
    model: "openai/gpt-4o-mini",
    apiKey: "sk-test",
    sessionOnlyKey: false,
  };
}

beforeEach(() => {
  vi.unstubAllGlobals();
});

describe("modelCapabilities", () => {
  it("happy: parses OpenRouter metadata incl vision/tools/pricing", () => {
    const caps = parseOpenRouterModels(OPENROUTER_ENTRY);
    expect(caps).toHaveLength(2);
    expect(caps[0]).toMatchObject({
      id: "openai/gpt-4o-mini",
      contextLength: 128000,
      supportsVision: true,
      supportsTools: true,
    });
    expect(caps[0].pricing?.prompt).toBeCloseTo(0.00000015);
    expect(caps[0].pricing?.prompt).toBe(0.00000015);
    expect(caps[0].pricing?.completion).toBe(0.0000006);
    expect(caps[1].supportsVision).toBeUndefined();
  });

  it("happy: OpenRouter catalog > 60 models still finds active model and parses Ollama/AIRunner capabilities", async () => {
    const many = Array.from({ length: 100 }, (_, i) => ({
      id: `vendor/model-${i}`,
      context_length: 16384,
    }));
    many[85] = { id: "openai/gpt-4o-mini", context_length: 128000 };
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(JSON.stringify({ data: many }))),
    );
    const fetched = await fetchModelCapabilities(openrouterConfig());
    expect(fetched.some((m) => m.id === "openai/gpt-4o-mini")).toBe(true);
    expect(
      fetched.find((m) => m.id === "openai/gpt-4o-mini")?.contextLength,
    ).toBe(128000);

    const ollama = parseOllamaShow(
      {
        capabilities: ["completion", "vision", "tools"],
        model_info: { "llama.context_length": 32768 },
      },
      "llava",
    );
    expect(ollama).toMatchObject({
      id: "llava",
      contextLength: 32768,
      supportsVision: true,
      supportsTools: true,
    });

    const airunner = parseAirRunnerModels({
      models: [
        { id: "qwen", n_ctx: 16384, supports_vision: true, supports_tools: true },
      ],
    });
    expect(airunner[0]).toMatchObject({
      id: "qwen",
      contextLength: 16384,
      supportsVision: true,
      supportsTools: true,
    });
  });

  it("happy: budget prefers match, then FALLBACK_CONTEXT_LENGTH (never capabilities[0]), minus 15% reserve", () => {
    expect(
      resolveContextBudget({
        capabilities: [{ id: "a", contextLength: 10000 }],
        modelId: "a",
      }),
    ).toBe(8500);
    expect(
      resolveContextBudget({
        capabilities: [{ id: "unrelated", contextLength: 200000 }],
        modelId: "missing-model",
      }),
    ).toBe(Math.floor(8192 * 0.85));
    expect(resolveContextBudget({})).toBe(Math.floor(8192 * 0.85));
    expect(resolveContextBudget({ override: 4000 })).toBe(3400);
  });

  it("sad: Ollama !res.ok responses do not crash capability fetch", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response("Not Found", { status: 404 })),
    );
    await expect(
      fetchModelCapabilities({
        kind: "ollama",
        baseUrl: "http://127.0.0.1:11434/v1",
        model: "llama3.2",
        apiKey: "",
        sessionOnlyKey: false,
      }),
    ).resolves.toEqual([]);
  });

  it("happy: probe populates capabilities from OpenRouter", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (String(url).endsWith("/models")) {
          return new Response(JSON.stringify(OPENROUTER_ENTRY));
        }
        throw new Error(`unexpected ${url}`);
      }),
    );
    const result = await probeDirectProvider(openrouterConfig());
    expect(result.ok).toBe(true);
    expect(result.models).toContain("openai/gpt-4o-mini");
    expect(result.capabilities?.[0].contextLength).toBe(128000);
  });

  it("sad: missing key and bad URLs fail with actionable messages", async () => {
    const noKey = await probeDirectProvider({
      ...openrouterConfig(),
      apiKey: "",
    });
    expect(noKey.ok).toBe(false);
    const badUrl = await probeDirectProvider({
      ...openrouterConfig(),
      kind: "ollama",
      baseUrl: "https://evil.example.com/v1",
    });
    expect(badUrl.ok).toBe(false);
    expect(badUrl.message).toContain("loopback");
  });

  it("sad: capability fetch never throws when native endpoints vanish", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new Error("NetworkError");
      }),
    );
    await expect(
      fetchModelCapabilities({
        kind: "ollama",
        baseUrl: "http://127.0.0.1:11434/v1",
        model: "llama3.2",
        apiKey: "",
        sessionOnlyKey: false,
      }),
    ).resolves.toEqual([]);
  });

  it("bad: hostile model ids do not break parsing", () => {
    const caps = parseOpenRouterModels({
      data: [{ id: "<script>alert(1)</script>", context_length: -5 }],
    });
    expect(caps).toHaveLength(1);
    expect(caps[0].contextLength).toBeUndefined();
  });
});
