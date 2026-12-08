import { DEFAULT_MODELS } from "./defaults";
import {
  buildHeaders,
  formatConnectionError,
  normalizedBaseUrl,
  readErrorBody,
  type DirectChatMessage,
} from "./directChatHttp";
import { fetchModelCapabilities } from "./modelCapabilities";
import { messageText } from "./types";
import { validateDirectBaseUrl } from "./urlValidation";
import type {
  DirectProbeResult,
  LocalCharacter,
  LocalMessage,
  LocalProviderConfig,
} from "./types";

export { validateDirectBaseUrl };
export type { DirectChatMessage };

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

export function buildDirectChatMessages(params: {
  character: LocalCharacter;
  history: LocalMessage[];
}): DirectChatMessage[] {
  const { character, history } = params;
  const messages: DirectChatMessage[] = [];
  if (character.systemPrompt.trim()) {
    messages.push({ role: "system", content: character.systemPrompt.trim() });
  }
  for (const msg of history) {
    if (msg.error || msg.deletedAt) continue;
    const text = messageText(msg).trim();
    if (!text) continue;
    messages.push({ role: msg.role, content: text });
  }
  return messages;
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
    const capabilities = await fetchModelCapabilities(config);
    const withMeta = capabilities.length > 0 ? capabilities : undefined;
    return {
      ok: true,
      models,
      capabilities: withMeta,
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
  preparedMessages?: DirectChatMessage[];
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
  const messages =
    params.preparedMessages ?? buildDirectChatMessages({ character, history });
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
