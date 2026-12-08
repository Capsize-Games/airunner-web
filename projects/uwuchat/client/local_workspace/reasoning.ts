export function splitReasoningContent(raw: string): {
  reasoning: string;
  clean: string;
} {
  if (!raw) return { reasoning: "", clean: "" };
  const openTag = raw.indexOf("<think>");
  const closeTag = raw.indexOf("</think>");
  if (openTag >= 0 && closeTag > openTag) {
    return {
      reasoning: raw.slice(openTag + 7, closeTag).trim(),
      clean: (raw.slice(0, openTag) + raw.slice(closeTag + 8)).trim(),
    };
  }
  if (openTag >= 0) {
    return {
      reasoning: raw.slice(openTag + 7).trim(),
      clean: raw.slice(0, openTag).trim(),
    };
  }
  return { reasoning: "", clean: raw };
}

export function parseDeltaChunk(line: string): {
  text: string;
  reasoning: string;
  done: boolean;
} {
  const empty = { text: "", reasoning: "", done: false };
  const trimmed = line.trim();
  if (!trimmed.startsWith("data:")) return empty;
  const payload = trimmed.slice(5).trim();
  if (!payload) return empty;
  if (payload === "[DONE]") return { text: "", reasoning: "", done: true };
  try {
    const json = JSON.parse(payload) as {
      error?: { message?: string };
      choices?: Array<{
        delta?: { content?: string; reasoning?: string; reasoning_content?: string };
        message?: { content?: string; reasoning?: string; reasoning_content?: string };
      }>;
    };
    if (json.error?.message) throw new Error(json.error.message);
    const delta = json.choices?.[0]?.delta ?? json.choices?.[0]?.message;
    return {
      text: delta?.content ?? "",
      reasoning: delta?.reasoning ?? delta?.reasoning_content ?? "",
      done: false,
    };
  } catch (err) {
    if (err instanceof Error && !err.message.includes("JSON")) throw err;
    return empty;
  }
}
