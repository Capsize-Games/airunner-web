import { DEFAULT_MODELS } from "./defaults";
import { validateDirectBaseUrl } from "./urlValidation";
import { buildChatMessages } from "./chatPayload";
import type { VisionImageInput } from "./chatPayload";
import { parseDeltaChunk, splitReasoningContent } from "./reasoning";
import type {
  DirectProbeResult,
  LocalCharacter,
  LocalMessage,
  LocalProviderConfig,
} from "./types";

export { validateDirectBaseUrl };
export { parseDeltaChunk, splitReasoningContent };
export type { VisionImageInput };

function normalizedBaseUrl(config: LocalProviderConfig): string {
  return validateDirectBaseUrl(config.kind, config.baseUrl);
}

function buildHeaders(config: LocalProviderConfig): Record<string, string> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    Accept: "text/event-stream, application/json",
  };
  const key = config.apiKey.trim();
  if (key) {
    headers.Authorization = `Bearer ${key}`;
    if (config.kind === "airunner") headers["X-AIRunner-Token"] = key;
  }
  if (config.kind === "openrouter") {
    headers["HTTP-Referer"] = "https://uwuchat.com";
    headers["X-Title"] = "UwUChat";
  }
  return headers;
}

function formatConnectionError(config: LocalProviderConfig, err: unknown): string {
  if (err instanceof DOMException && err.name === "AbortError") {
    return "Generation stopped.";
  }
  const msg = err instanceof Error ? err.message : String(err);
  if (msg.includes("Failed to fetch") || msg.includes("NetworkError")) {
    if (config.kind === "airunner") {
      return "Could not reach your local AI Runner engine. Make sure Capsize-Games/airunner is running.";
    }
    if (config.kind === "ollama") {
      return "Could not reach Ollama. Ensure Ollama is running.";
    }
    return "Network error reaching OpenRouter. Check your connection.";
  }
  return msg || "Could not complete the chat request.";
}

async function readErrorBody(res: Response, config: LocalProviderConfig): Promise<string> {
  if (res.status === 401 || res.status === 403) {
    if (config.kind === "airunner") return "AI Runner rejected the request (401).";
    return "Your API key was rejected (401).";
  }
  try {
    const data = (await res.json()) as { error?: { message?: string } | string; detail?: string };
    if (typeof data.error === "string") return data.error;
    if (data.error?.message) return data.error.message;
    if (data.detail) return data.detail;
  } catch { /* Fall back to HTTP status. */ }
  return `Provider returned HTTP ${res.status}.`;
}

export async function probeDirectProvider(config: LocalProviderConfig): Promise<DirectProbeResult> {
  if (config.kind === "openrouter" && !config.apiKey.trim()) {
    return { ok: false, models: [], message: "Paste your OpenRouter API key first." };
  }
  let base: string;
  try {
    base = normalizedBaseUrl(config);
  } catch (err) {
    return { ok: false, models: [], message: err instanceof Error ? err.message : "Invalid provider URL." };
  }
  try {
    const res = await fetch(`${base}/models`, { headers: buildHeaders(config) });
    if (!res.ok) return { ok: false, models: [], message: await readErrorBody(res, config) };
    const json = (await res.json()) as { data?: Array<{ id?: string }> };
    const models = (json.data ?? []).map((m) => String(m.id ?? "").trim()).filter(Boolean).slice(0, 60);
    return { ok: true, models, message: models.length ? `Connected (${models.length} available).` : "Connected to provider." };
  } catch (err) {
    return { ok: false, models: [], message: formatConnectionError(config, err) };
  }
}

export async function streamDirectChat(params: {
  config: LocalProviderConfig;
  character: LocalCharacter;
  history: LocalMessage[];
  signal?: AbortSignal;
  onToken: (accumulated: string) => void;
  onReasoning?: (accumulated: string) => void;
  personaBlock?: string;
  visionImages?: VisionImageInput[];
  visionCapable?: boolean;
}): Promise<string> {
  const { config, character, history, signal, onToken, onReasoning } = params;
  if (config.kind === "openrouter" && !config.apiKey.trim()) {
    throw new Error("Add your OpenRouter API key before sending a message.");
  }
  const messages = buildChatMessages(
    character.systemPrompt,
    params.personaBlock ?? "",
    history,
    params.visionImages ?? [],
    params.visionCapable ?? false,
    config.kind === "airunner",
  );
  const url = `${normalizedBaseUrl(config)}/chat/completions`;
  let res: Response;
  try {
    res = await fetch(url, {
      method: "POST",
      headers: buildHeaders(config),
      signal,
      body: JSON.stringify({ model: config.model.trim() || DEFAULT_MODELS[config.kind], messages, temperature: character.temperature, stream: true }),
    });
  } catch (err) {
    throw new Error(formatConnectionError(config, err));
  }
  if (!res.ok) throw new Error(await readErrorBody(res, config));
  const contentType = res.headers.get("content-type") ?? "";
  if (!res.body || contentType.includes("application/json")) {
    const data = (await res.json()) as { choices?: Array<{ message?: { content?: string; reasoning?: string; reasoning_content?: string } }> };
    const rawText = data.choices?.[0]?.message?.content ?? "";
    const rawReason = data.choices?.[0]?.message?.reasoning ?? data.choices?.[0]?.message?.reasoning_content ?? "";
    const split = splitReasoningContent(rawText);
    const reasoning = [rawReason, split.reasoning].filter(Boolean).join("\n");
    if (reasoning && onReasoning) onReasoning(reasoning);
    onToken(split.clean);
    (onToken as { reasoning?: string }).reasoning = reasoning;
    return split.clean;
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let accumulated = "";
  let accumulatedReasoning = "";
  const pushThinking = (value: string): void => {
    if (!value) return;
    accumulatedReasoning += value;
    if (onReasoning) onReasoning(accumulatedReasoning);
  };
  const finishStream = (text: string, reasoning: string): string => {
    const split = splitReasoningContent(text);
    const merged = [reasoning, split.reasoning].filter(Boolean).join("\n");
    if (split.clean !== text) onToken(split.clean);
    (onToken as { reasoning?: string }).reasoning = merged;
    return split.clean;
  };
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split(/\r?\n/);
      buffer = lines.pop() ?? "";
      for (const line of lines) {
        const parsed = parseDeltaChunk(line);
        if (parsed.text) {
          const split = splitReasoningContent(parsed.text);
          if (split.reasoning) pushThinking(split.reasoning);
          if (split.clean) onToken((accumulated += split.clean));
        }
        if (parsed.reasoning) pushThinking(parsed.reasoning);
        if (parsed.done) return finishStream(accumulated, accumulatedReasoning);
      }
    }
    const last = buffer.trim() ? parseDeltaChunk(buffer) : null;
    if (last?.text) {
      const split = splitReasoningContent(last.text);
      if (split.reasoning) pushThinking(split.reasoning);
      if (split.clean) onToken((accumulated += split.clean));
    }
    if (last?.reasoning) pushThinking(last.reasoning);
  } catch (err) {
    const aborted = signal?.aborted || (err instanceof DOMException && err.name === "AbortError");
    if (aborted) return accumulated;
    throw err;
  }
  return finishStream(accumulated, accumulatedReasoning);
}
