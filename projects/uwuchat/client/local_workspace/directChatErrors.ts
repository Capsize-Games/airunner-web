import { validateDirectBaseUrl } from "./urlValidation";
import type { LocalProviderConfig } from "./types";

export function normalizedBaseUrl(config: LocalProviderConfig): string {
  return validateDirectBaseUrl(config.kind, config.baseUrl);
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
