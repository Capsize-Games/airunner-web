import { DEFAULT_MODELS } from "./defaults";
import { validateDirectBaseUrl } from "./urlValidation";
import type { LocalProviderConfig } from "./types";

export function normalizedBaseUrl(config: LocalProviderConfig): string {
  return validateDirectBaseUrl(config.kind, config.baseUrl);
}

export function buildHeaders(
  config: LocalProviderConfig,
): Record<string, string> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    Accept: "text/event-stream, application/json",
  };
  const key = config.apiKey.trim();
  if (key) {
    headers.Authorization = `Bearer ${key}`;
    if (config.kind === "airunner") {
      headers["X-AIRunner-Token"] = key;
    }
  }
  if (config.kind === "openrouter") {
    headers["HTTP-Referer"] = "https://uwuchat.com";
    headers["X-Title"] = "UwUChat";
  }
  return headers;
}

export function formatConnectionError(
  config: LocalProviderConfig,
  err: unknown,
): string {
  if (err instanceof DOMException && err.name === "AbortError") {
    return "Generation stopped.";
  }
  const msg = err instanceof Error ? err.message : String(err);
  if (msg.includes("Failed to fetch") || msg.includes("NetworkError")) {
    if (config.kind === "airunner") {
      return (
        "Could not reach your local AI Runner engine. Make sure " +
        "Capsize-Games/airunner is running on " +
        `${normalizedBaseUrl(config)} and accepts your browser origin.`
      );
    }
    if (config.kind === "ollama") {
      return (
        "Could not reach Ollama. Ensure Ollama is running and started with " +
        'OLLAMA_ORIGINS="https://uwuchat.com" (or "*").'
      );
    }
    return "Network error reaching OpenRouter. Check your connection.";
  }
  return msg || "Could not complete the chat request.";
}

export async function readErrorBody(
  res: Response,
  config: LocalProviderConfig,
): Promise<string> {
  if (res.status === 401 || res.status === 403) {
    if (config.kind === "airunner") {
      return (
        "AI Runner rejected the request (401). Paste your loopback token " +
        "from ~/.local/share/airunner/config/loopback_token in Provider Setup."
      );
    }
    return "Your API key was rejected (401). Check your key in Provider Setup.";
  }
  try {
    const data = (await res.json()) as {
      error?: { message?: string } | string;
      detail?: string;
    };
    if (typeof data.error === "string") return data.error;
    if (data.error?.message) return data.error.message;
    if (data.detail) return data.detail;
  } catch {
    // Fall back to HTTP status text.
  }
  return `Provider returned HTTP ${res.status}.`;
}

export interface DirectChatMessage {
  role: "system" | "user" | "assistant";
  content: string;
}

/**
 * Single non-streaming completion used for summaries, fact extraction,
 * and local card-draft generation. Never called unless the caller
 * explicitly opted in (BYOK spend guard lives with the caller).
 */
export async function completeDirectChatOnce(params: {
  config: LocalProviderConfig;
  messages: DirectChatMessage[];
  modelOverride?: string;
  maxTokens?: number;
  signal?: AbortSignal;
}): Promise<string> {
  const { config, messages, signal } = params;
  const url = `${normalizedBaseUrl(config)}/chat/completions`;
  let res: Response;
  try {
    res = await fetch(url, {
      method: "POST",
      headers: buildHeaders(config),
      signal,
      body: JSON.stringify({
        model:
          (params.modelOverride ?? "").trim() ||
          config.model.trim() ||
          DEFAULT_MODELS[config.kind],
        messages,
        temperature: 0.3,
        max_tokens: params.maxTokens ?? 512,
        stream: false,
      }),
    });
  } catch (err) {
    throw new Error(formatConnectionError(config, err));
  }
  if (!res.ok) throw new Error(await readErrorBody(res, config));
  const data = (await res.json()) as {
    choices?: Array<{ message?: { content?: string } }>;
  };
  return data.choices?.[0]?.message?.content ?? "";
}
