import { DEFAULT_MODELS } from "./defaults";
import { buildHeaders, normalizedBaseUrl } from "./directChatHttp";
import type { LocalProviderConfig, ModelCapabilities } from "./types";
import { validateDirectOrigin } from "./urlValidation";

export const FALLBACK_CONTEXT_LENGTH = 8192;
const MAX_CAPABILITY_MODELS = 60;
const MAX_OPENROUTER_PARSE = 2000;

function toPositiveInt(value: unknown): number | undefined {
  const num = typeof value === "number" ? value : Number(value);
  return Number.isFinite(num) && num > 0 ? Math.floor(num) : undefined;
}

function toPrice(value: unknown): number | undefined {
  if (value === undefined || value === null || value === "") return undefined;
  const num = typeof value === "number" ? value : Number(value);
  return Number.isFinite(num) && num >= 0 ? num : undefined;
}

function parsePricing(raw: unknown): ModelCapabilities["pricing"] {
  if (!raw || typeof raw !== "object") return undefined;
  const rec = raw as Record<string, unknown>;
  const prompt = toPrice(rec.prompt);
  const completion = toPrice(rec.completion);
  if (prompt === undefined && completion === undefined) return undefined;
  return { prompt, completion };
}

function toBoolFlag(value: unknown): boolean | undefined {
  return typeof value === "boolean" ? value : undefined;
}

/** OpenRouter `/v1/models` entries carry the richest metadata. */
export function parseOpenRouterModels(json: unknown): ModelCapabilities[] {
  if (!json || typeof json !== "object") return [];
  const data = (json as { data?: unknown }).data;
  if (!Array.isArray(data)) return [];
  const out: ModelCapabilities[] = [];
  for (const entry of data.slice(0, MAX_OPENROUTER_PARSE)) {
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
      contextLength: toPositiveInt(rec.context_length),
      supportsVision:
        modalities.length > 0 ? modalities.includes("image") : undefined,
      supportsTools:
        supported.length > 0 ? supported.includes("tools") : undefined,
      pricing: parsePricing(rec.pricing),
    });
  }
  return out;
}

function prioritizeModels(
  models: ModelCapabilities[],
  priorityIds: string[],
  limit = MAX_CAPABILITY_MODELS,
): ModelCapabilities[] {
  if (models.length <= limit) return models;
  const wanted = new Set(priorityIds.map((id) => id.trim()).filter(Boolean));
  const head = models.filter((m) => wanted.has(m.id));
  const tail = models.filter((m) => !wanted.has(m.id));
  return [...head, ...tail].slice(0, Math.max(limit, head.length));
}

export function parseOllamaShow(
  json: unknown,
  model: string,
): ModelCapabilities {
  const rec =
    json && typeof json === "object" ? (json as Record<string, unknown>) : {};
  const info =
    rec.model_info && typeof rec.model_info === "object"
      ? (rec.model_info as Record<string, unknown>)
      : {};
  let contextLength: number | undefined;
  for (const [key, value] of Object.entries(info)) {
    if (key.toLowerCase().includes("context_length")) {
      contextLength = toPositiveInt(value);
      if (contextLength !== undefined) break;
    }
  }
    const show = rec.capabilities;
    const capsArr = Array.isArray(show)
      ? show.map((c) => String(c).toLowerCase())
      : [];
    const hasVisionInfo =
      Boolean(rec.projector_info && typeof rec.projector_info === "object") ||
      Object.keys(info).some((k) => /vision|mmproj/i.test(k));
    const tpl = typeof rec.template === "string" ? rec.template : "";
    const hasCaps = capsArr.length > 0;
    return {
      id: model,
      contextLength,
      supportsVision:
        capsArr.includes("vision") || hasVisionInfo ? true : hasCaps ? false : undefined,
      supportsTools:
        capsArr.includes("tools") || tpl.includes(".Tools") ? true : hasCaps ? false : undefined,
    };
}

export function parseAirRunnerModels(json: unknown): ModelCapabilities[] {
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
        toPositiveInt(item.context_length) ??
        toPositiveInt(item.contextLength) ??
        toPositiveInt(item.n_ctx);
      const modalities = Array.isArray(item.input_modalities)
        ? item.input_modalities.map(String)
        : Array.isArray(item.modalities)
          ? item.modalities.map(String)
          : [];
      const params = Array.isArray(item.supported_parameters)
        ? item.supported_parameters.map(String)
        : [];
      const supportsVision =
        toBoolFlag(item.supports_vision) ??
        toBoolFlag(item.supportsVision) ??
        toBoolFlag(item.vision) ??
        (modalities.length > 0 ? modalities.includes("image") : undefined);
      const supportsTools =
        toBoolFlag(item.supports_tools) ??
        toBoolFlag(item.supportsTools) ??
        toBoolFlag(item.tools) ??
        (params.length > 0 ? params.includes("tools") : undefined);
      return { id, contextLength: ctx, supportsVision, supportsTools };
    })
    .filter((item): item is ModelCapabilities => item !== null);
}

function fetchJson(url: string, config: LocalProviderConfig) {
  return fetch(url, { method: "GET", headers: buildHeaders(config) }).then((res) => {
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res.json() as Promise<unknown>;
  });
}

async function fetchOllamaCapabilities(
  origin: string,
  model: string,
): Promise<ModelCapabilities[]> {
  let caps: ModelCapabilities | null = null;
  const showRes = await fetch(`${origin}/api/show`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name: model }),
  });
  if (showRes.ok) {
    caps = parseOllamaShow(await showRes.json(), model);
  }
  try {
    const tagsRes = await fetch(`${origin}/api/tags`);
    if (!tagsRes.ok) return caps ? [caps] : [];
    const tags = (await tagsRes.json()) as {
      models?: Array<{ name?: string }>;
    };
    const names = (tags.models ?? [])
      .map((m) => String(m.name ?? "").trim())
      .filter(Boolean)
      .slice(0, MAX_CAPABILITY_MODELS);
    if (caps && !names.includes(model)) names.unshift(model);
    return names.map((id) => (id === model && caps ? caps : { id }));
  } catch {
    return caps ? [caps] : [];
  }
}

export async function fetchModelCapabilities(
  config: LocalProviderConfig,
): Promise<ModelCapabilities[]> {
  try {
    if (config.kind === "openrouter") {
      const json = await fetchJson(`${normalizedBaseUrl(config)}/models`, config);
      return prioritizeModels(parseOpenRouterModels(json), [
        config.model,
        config.summarizerModel ?? "",
      ]);
    }
    const origin = validateDirectOrigin(config.kind, config.baseUrl);
    if (config.kind === "ollama") {
      return await fetchOllamaCapabilities(origin, config.model.trim() || DEFAULT_MODELS.ollama);
    }
    const parsed = parseAirRunnerModels(await fetchJson(`${origin}/api/v1/llm/models`, config));
    return parsed.length > 0 ? parsed : [{ id: config.model.trim() || DEFAULT_MODELS.airunner }];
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
  const ctx = match?.contextLength ?? fallback;
  return Math.floor(ctx * 0.85);
}
