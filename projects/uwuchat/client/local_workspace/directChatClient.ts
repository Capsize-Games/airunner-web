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
import { buildChatMessages, type VisionImageInput } from "./chatPayload";
import {
  createReasoningStreamParser,
  extractUsage,
  parseDeltaChunk,
  splitReasoningContent,
} from "./reasoning";
import type {
  DirectProbeResult,
  LocalCharacter,
  LocalMessage,
  LocalProviderConfig,
  MessageUsage,
} from "./types";

export { validateDirectBaseUrl };
export type { DirectChatMessage };
export { createReasoningStreamParser, parseDeltaChunk, splitReasoningContent };
export type { VisionImageInput };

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
  preparedMessages?: Array<DirectChatMessage | Record<string, unknown>>;
  signal?: AbortSignal;
  onToken: (accumulated: string) => void;
  onReasoning?: (accumulated: string) => void;
  onUsage?: (usage: MessageUsage) => void;
  personaBlock?: string;
  visionImages?: VisionImageInput[];
  visionCapable?: boolean;
}): Promise<string> {
  const { config, character, history, signal, onToken, onReasoning, onUsage } =
    params;
  if (config.kind === "openrouter" && !config.apiKey.trim()) {
    throw new Error(
      "Add your OpenRouter API key (or connect your local AI Runner engine) " +
        "in Provider Setup before sending a message.",
    );
  }
  const messages =
    params.preparedMessages ??
    buildChatMessages(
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
      usage?: { prompt_tokens?: unknown; completion_tokens?: unknown };
      choices?: Array<{
        message?: {
          content?: string;
          reasoning?: string;
          reasoning_content?: string;
        };
      }>;
    };
    const rawText = data.choices?.[0]?.message?.content ?? "";
    const rawReason =
      data.choices?.[0]?.message?.reasoning ??
      data.choices?.[0]?.message?.reasoning_content ??
      "";
    const split = splitReasoningContent(rawText);
    const reasoning = [rawReason, split.reasoning].filter(Boolean).join("\n");
    if (reasoning && onReasoning) onReasoning(reasoning);
    const usage = extractUsage(data.usage);
    if (usage && onUsage) onUsage(usage);
    onToken(split.clean);
    (onToken as { reasoning?: string }).reasoning = reasoning;
    return split.clean;
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  const parser = createReasoningStreamParser();
  let buffer = "";
  let lastContent = "";
  let lastReasoning = "";

  const pushChunk = (parsed: ReturnType<typeof parseDeltaChunk>): void => {
    if (parsed.usage && onUsage) onUsage(parsed.usage);
    if (!parsed.text && !parsed.reasoning) return;
    const snap = parser.push({
      text: parsed.text,
      reasoning: parsed.reasoning,
    });
    if (snap.reasoning !== lastReasoning) {
      lastReasoning = snap.reasoning;
      onReasoning?.(lastReasoning);
    }
    if (snap.content !== lastContent) {
      lastContent = snap.content;
      onToken(lastContent);
    }
  };

  const finishStream = (): string => {
    const flushed = parser.flush();
    if (flushed.reasoning !== lastReasoning) {
      lastReasoning = flushed.reasoning;
      onReasoning?.(lastReasoning);
    }
    if (flushed.content !== lastContent) {
      lastContent = flushed.content;
      onToken(lastContent);
    }
    (onToken as { reasoning?: string }).reasoning = flushed.reasoning;
    return flushed.content;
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
        pushChunk(parsed);
        if (parsed.done) return finishStream();
      }
    }
    if (buffer.trim()) {
      pushChunk(parseDeltaChunk(buffer));
    }
  } catch (err) {
    const aborted =
      signal?.aborted ||
      (err instanceof DOMException && err.name === "AbortError");
    if (aborted) return finishStream();
    throw err;
  }
  return finishStream();
}
