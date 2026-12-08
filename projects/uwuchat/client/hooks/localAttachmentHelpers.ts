import {
  blobToDataUrl,
  objectUrlForBlob,
  validateAttachmentFile,
} from "../local_workspace/attachments";
import type { LocalMessage, LocalProviderConfig } from "../local_workspace/types";
import type { VoiceErrorCode } from "./useVoice";

export function localizeVoiceError(
  code: VoiceErrorCode,
  t: (key: string) => string,
): string {
  switch (code) {
    case "mic-denied":
      return t("localChat.voice.err_mic_denied");
    case "browser-voice-missing":
      return t("localChat.voice.err_browser_missing");
    case "stt-failed":
      return t("localChat.voice.err_stt_failed");
    case "tts-failed":
      return t("localChat.voice.err_tts_failed");
    case "empty-transcript":
      return t("localChat.voice.err_empty_transcript");
    case "backend-unreachable":
      return t("localChat.voice.err_backend_unreachable");
    default:
      return "";
  }
}

export interface PendingAttachment {
  id: string;
  name: string;
  mime: string;
  url: string;
  dataUrl?: string;
  blob: Blob;
}

export function isModelVisionCapable(provider: LocalProviderConfig): boolean {
  if (provider.kind === "airunner") return false;
  const active = (provider.capabilitiesCache ?? []).find(
    (c) => c.id === provider.model.trim(),
  );
  return active?.supportsVision ?? true;
}

export function collectBlobIdsFromMessages(messages: LocalMessage[]): string[] {
  const ids: string[] = [];
  for (const msg of messages) {
    for (const part of msg.parts) {
      if (part.kind === "image" || part.kind === "file") {
        ids.push(part.blobId);
      }
    }
  }
  return ids;
}

export async function validatePendingFiles(
  files: FileList | File[],
  existingCount: number,
  rejectedFallback: string,
): Promise<{ accepted: PendingAttachment[]; error: string }> {
  let count = existingCount;
  const accepted: PendingAttachment[] = [];
  let error = "";
  for (const file of [...files] as File[]) {
    try {
      const valid = await validateAttachmentFile(
        file as Blob & { name?: string; type?: string },
        count,
      );
      count += 1;
      const url = objectUrlForBlob(valid.blobId, valid.blob);
      const dataUrl = valid.mime.startsWith("image/")
        ? await blobToDataUrl(valid.blob).catch(() => undefined)
        : undefined;
      accepted.push({
        id: valid.blobId,
        name: valid.name,
        mime: valid.mime,
        url,
        dataUrl,
        blob: valid.blob,
      });
    } catch (err) {
      error = err instanceof Error ? err.message : rejectedFallback;
      break;
    }
  }
  return { accepted, error };
}
