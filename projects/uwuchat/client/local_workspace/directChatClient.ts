import { DEFAULT_MODELS } from "./defaults";
import { validateDirectBaseUrl } from "./urlValidation";
import type {
  DirectProbeResult,
  LocalCharacter,
  LocalMessage,
  LocalProviderConfig,
} from "./types";

export { validateDirectBaseUrl };

interface OpenAIMessage {
  role: "system" | "user" | "assistant";
  content: string;
}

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

function parseDeltaContent(line: string): { text: string; done: boolean } {
  const trimmed = line.trim();
  if (!trimmed.startsWith("data:")) return { text: "", done: false };
  const payload = trimmed.slice(5).trim();
  if (!payload) return { text: "", done: false };
  if (payload === "[DONE]") return { text: "", done: true };
  try {
    const json = JSON.parse(payload) as {
      error?: { message?: string };
      choices?: Array<{
        delta?: { content?: string };
        message?: { content?: string };
      }>;
    };
    if (json.error?.message) {
      throw new Error(json.error.message);
    }
    const choice = json.choices?.[0];
    const text = choice?.delta?.content ?? choice?.message?.content ?? "";
    return { text, done: false };
  } catch (err) {
    if (err instanceof Error && !err.message.includes("JSON")) throw err;
    return { text: "", done: false };
  }
}

function formatConnectionError(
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

async function readErrorBody(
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

export async function probeDirectProvider(
  config: LocalProviderConfig,
): Promise<DirectProbeResult> {
  if (config.kind === "openrouter" && !config.apiKey.trim()) {
    return {
      ok: false,
      models: [],
      message: "Paste your OpenRouter API key first.",
    };
  }
  let base: string;
  try {
    base = normalizedBaseUrl(config);
  } catch (err) {
    return {
      ok: false,
      models: [],
      message: err instanceof Error ? err.message : "Invalid provider URL.",
    };
  }
  try {
    const res = await fetch(`${base}/models`, {
      method: "GET",
      headers: buildHeaders(config),
    });
    if (!res.ok) {
      return {
        ok: false,
        models: [],
        message: await readErrorBody(res, config),
      };
    }
    const json = (await res.json()) as { data?: Array<{ id?: string }> };
    const models = (json.data ?? [])
      .map((item) => String(item.id ?? "").trim())
      .filter(Boolean)
      .slice(0, 60);
    return {
      ok: true,
      models,
      message: models.length
        ? `Connected (${models.length} model${models.length === 1 ? "" : "s"} available).`
        : "Connected to provider.",
    };
  } catch (err) {
    return {
      ok: false,
      models: [],
      message: formatConnectionError(config, err),
    };
  }
}

export async function streamDirectChat(params: {
  config: LocalProviderConfig;
  character: LocalCharacter;
  history: LocalMessage[];
  signal?: AbortSignal;
  onToken: (accumulated: string) => void;
}): Promise<string> {
  const { config, character, history, signal, onToken } = params;
  if (config.kind === "openrouter" && !config.apiKey.trim()) {
    throw new Error(
      "Add your OpenRouter API key (or connect your local AI Runner engine) " +
      "in Provider Setup before sending a message.",
    );
  }
  const messages: OpenAIMessage[] = [];
  if (character.systemPrompt.trim()) {
    messages.push({ role: "system", content: character.systemPrompt.trim() });
  }
  for (const msg of history.filter((m) => !m.error && m.content.trim())) {
    messages.push({ role: msg.role, content: msg.content });
  }
  const url = `${normalizedBaseUrl(config)}/chat/completions`;
  let res: Response;
  try {
    res = await fetch(url, {
      method: "POST",
      headers: buildHeaders(config),
      signal,
      body: JSON.stringify({
        model: config.model.trim() || DEFAULT_MODELS[config.kind],
        messages,
        temperature: character.temperature,
        stream: true,
      }),
    });
  } catch (err) {
    throw new Error(formatConnectionError(config, err));
  }
  if (!res.ok) {
    throw new Error(await readErrorBody(res, config));
  }
  const contentType = res.headers.get("content-type") ?? "";
  if (!res.body || contentType.includes("application/json")) {
    const data = (await res.json()) as {
      choices?: Array<{ message?: { content?: string } }>;
    };
    const text = data.choices?.[0]?.message?.content ?? "";
    onToken(text);
    return text;
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let accumulated = "";
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split(/\r?\n/);
      buffer = lines.pop() ?? "";
      for (const line of lines) {
        const parsed = parseDeltaContent(line);
        if (parsed.text) onToken((accumulated += parsed.text));
        if (parsed.done) return accumulated;
      }
    }
    const last = buffer.trim() ? parseDeltaContent(buffer) : null;
    if (last?.text) onToken((accumulated += last.text));
  } catch (err) {
    const aborted =
      signal?.aborted ||
      (err instanceof DOMException && err.name === "AbortError");
    if (aborted) return accumulated;
    throw err;
  }
  return accumulated;
}
