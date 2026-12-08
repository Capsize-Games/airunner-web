import { DEFAULT_MODELS } from "./defaults";
import { buildHeaders, normalizedBaseUrl } from "./directChatHttp";
import { validateDirectOrigin } from "./urlValidation";
import type { LocalProviderConfig, ModelCapabilities } from "./types";

export const FALLBACK_CONTEXT_LENGTH = 8192;
const MAX_CAPABILITY_MODELS = 60;

function toNumber(value: unknown): number | undefined {
  const num = typeof value === "number" ? value : Number(value);
  return Number.isFinite(num) && num > 0 ? Math.floor(num) : undefined;
}

function parsePricing(raw: unknown): ModelCapabilities["pricing"] {
  if (!raw || typeof raw !== "object") return undefined;
  const rec = raw as Record<string, unknown>;
  const prompt = toNumber(rec.prompt);
  const completion = toNumber(rec.completion);
  if (prompt === undefined && completion === undefined) return undefined;
  return { prompt, completion };
}

/** OpenRouter `/v1/models` entries carry the richest metadata. */
export function parseOpenRouterModels(json: unknown): ModelCapabilities[] {
  if (!json || typeof json !== "object") return [];
  const data = (json as { data?: unknown }).data;
  if (!Array.isArray(data)) return [];
  const out: ModelCapabilities[] = [];
  for (const entry of data.slice(0, MAX_CAPABILITY_MODELS)) {
    if (!entry || typeof entry !== "object") continue;
    const rec = entry as Record<string, unknown>;
    const id = String(rec.id ?? "").trim();
    if (!id) continue;
    const arch =
      rec.architecture && typeof rec.architecture === "object"
        ? (rec.architecture as Record<string, unknown>)
        : {};
    const modalities = Array.isArray(arch.input_modalities)
      ? arch.input_modalities.map(String)
      : [];
    const supported = Array.isArray(rec.supported_parameters)
      ? rec.supported_parameters.map(String)
      : [];
    out.push({
      id,
      contextLength: toNumber(rec.context_length),
      supportsVision:
        modalities.length > 0 ? modalities.includes("image") : undefined,
      supportsTools:
        supported.length > 0 ? supported.includes("tools") : undefined,
      pricing: parsePricing(rec.pricing),
    });
  }
  return out;
}

function parseOllamaShow(json: unknown, model: string): ModelCapabilities {
  const rec =
    json && typeof json === "object" ? (json as Record<string, unknown>) : {};
  const info =
    rec.model_info && typeof rec.model_info === "object"
      ? (rec.model_info as Record<string, unknown>)
      : {};
  let contextLength: number | undefined;
  for (const [key, value] of Object.entries(info)) {
    if (key.toLowerCase().includes("context_length")) {
      contextLength = toNumber(value);
      if (contextLength !== undefined) break;
    }
  }
  return { id: model, contextLength };
}

function parseAirRunnerModels(json: unknown): ModelCapabilities[] {
  if (!json || typeof json !== "object") return [];
  const rec = json as Record<string, unknown>;
  const list = Array.isArray(rec.data)
    ? rec.data
    : Array.isArray(rec.models)
      ? rec.models
      : [];
  return (list as unknown[])
    .slice(0, MAX_CAPABILITY_MODELS)
    .map((entry): ModelCapabilities | null => {
      if (typeof entry === "string") {
        const id = entry.trim();
        return id ? { id } : null;
      }
      if (!entry || typeof entry !== "object") return null;
      const item = entry as Record<string, unknown>;
      const id = String(item.id ?? item.name ?? "").trim();
      if (!id) return null;
      const ctx =
        toNumber(item.context_length) ??
        toNumber(item.contextLength) ??
        toNumber(item.n_ctx);
      return { id, contextLength: ctx };
    })
    .filter((item): item is ModelCapabilities => item !== null);
}

async function fetchJson(url: string, config: LocalProviderConfig) {
  const res = await fetch(url, {
    method: "GET",
    headers: buildHeaders(config),
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return (await res.json()) as unknown;
}

/**
 * Best-effort per-model metadata. Never throws: probe callers fall back
 * to user-editable defaults when a native endpoint is missing.
 */
export async function fetchModelCapabilities(
  config: LocalProviderConfig,
): Promise<ModelCapabilities[]> {
  try {
    if (config.kind === "openrouter") {
      const json = await fetchJson(
        `${normalizedBaseUrl(config)}/models`,
        config,
      );
      return parseOpenRouterModels(json);
    }
    const origin = validateDirectOrigin(config.kind, config.baseUrl);
    if (config.kind === "ollama") {
      const model = config.model.trim() || DEFAULT_MODELS.ollama;
      const shown = await (
        await fetch(`${origin}/api/show`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ name: model }),
        })
      ).json();
      const caps = parseOllamaShow(shown, model);
      try {
        const tags = (await (
          await fetch(`${origin}/api/tags`)
        ).json()) as {
          models?: Array<{ name?: string }>;
        };
        const names = (tags.models ?? [])
          .map((m) => String(m.name ?? "").trim())
          .filter(Boolean)
          .slice(0, MAX_CAPABILITY_MODELS);
        if (!names.includes(model)) names.unshift(model);
        return names.map((id) => (id === model ? caps : { id }));
      } catch {
        return [caps];
      }
    }
    const json = await fetchJson(`${origin}/api/v1/llm/models`, config);
    const parsed = parseAirRunnerModels(json);
    if (parsed.length > 0) return parsed;
    return [{ id: config.model.trim() || DEFAULT_MODELS.airunner }];
  } catch {
    return [];
  }
}

/** Budget = probed (or overridden) context minus a 15% safety reserve. */
export function resolveContextBudget(params: {
  capabilities?: ModelCapabilities[];
  modelId?: string;
  override?: number;
  fallback?: number;
}): number {
  const fallback = params.fallback ?? FALLBACK_CONTEXT_LENGTH;
  const override =
    params.override && Number.isFinite(params.override) && params.override > 0
      ? Math.floor(params.override)
      : undefined;
  if (override !== undefined) return Math.floor(override * 0.85);
  const match = (params.capabilities ?? []).find(
    (c) => c.id === (params.modelId ?? "").trim(),
  );
  const first = (params.capabilities ?? [])[0];
  const ctx =
    match?.contextLength ?? first?.contextLength ?? fallback;
  return Math.floor(ctx * 0.85);
}
