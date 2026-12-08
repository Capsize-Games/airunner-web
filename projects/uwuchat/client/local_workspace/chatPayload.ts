import { messageText } from "./types";
import type { LocalMessage } from "./types";

export interface VisionImageInput {
  blobId: string;
  dataUrl: string;
  mime: string;
}

export function buildChatMessages(
  systemPrompt: string,
  personaBlock: string,
  history: LocalMessage[],
  visionImages: VisionImageInput[],
  visionCapable: boolean,
  isAirunner: boolean,
): Array<Record<string, unknown>> {
  const out: Array<Record<string, unknown>> = [];
  const system = [systemPrompt.trim(), personaBlock.trim()]
    .filter(Boolean)
    .join("\n\n");
  if (system) out.push({ role: "system", content: system });
  const byBlob = new Map(visionImages.map((img) => [img.blobId, img]));
  for (
    const msg of history.filter(
      (m) =>
        !m.deletedAt &&
        !m.error &&
        (messageText(m).trim() ||
          m.parts.some((p) => p.kind === "image" || p.kind === "file")),
    )
  ) {
    const imageParts = msg.parts.filter(
      (p) => p.kind === "image" && byBlob.has(p.blobId),
    );
    if (msg.role === "user" && imageParts.length > 0 && visionCapable && !isAirunner) {
      const content: Array<Record<string, unknown>> = [
        { type: "text", text: messageText(msg) },
      ];
      for (const part of imageParts) {
        if (part.kind !== "image") continue;
        const found = byBlob.get(part.blobId);
        if (found) {
          content.push({ type: "image_url", image_url: { url: found.dataUrl } });
        }
      }
      out.push({ role: msg.role, content });
    } else {
      out.push({ role: msg.role, content: messageText(msg) });
    }
  }
  return out;
}
