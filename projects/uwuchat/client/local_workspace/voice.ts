import {
  validateCustomVoiceEndpoint,
  validateDirectOrigin,
} from "./urlValidation";
import {
  convertAudioBlobToWav16k,
  encodeWavPcm16Mono,
  wavBufferToBlob,
} from "./voiceAudio";
import type { LocalProviderKind, VoiceState } from "./types";

export type { VoiceState };
export type VoiceBackendKind = "airunner" | "custom" | "browser";
export { convertAudioBlobToWav16k, encodeWavPcm16Mono, wavBufferToBlob };

export const VOICE_PORTS = { airunner: 8080, localNode: 8188 } as const;

export function hasBrowserSTT(): boolean {
  if (typeof window === "undefined") return false;
  const w = window as unknown as Record<string, unknown>;
  return (
    typeof w.SpeechRecognition === "function" ||
    typeof w.webkitSpeechRecognition === "function"
  );
}

export function hasBrowserTTS(): boolean {
  if (typeof window === "undefined") return false;
  return "speechSynthesis" in window && "SpeechSynthesisUtterance" in window;
}

export function airunnerOrigin(rawUrl: string): string {
  return validateDirectOrigin("airunner", rawUrl);
}

export function resolveVoiceBackend(
  providerKind: string,
  voiceEndpoint?: string,
): VoiceBackendKind | null {
  if (providerKind === "airunner") return "airunner";
  const rawCustom = (voiceEndpoint ?? "").trim();
  if (rawCustom) {
    try {
      validateCustomVoiceEndpoint(rawCustom);
      return "custom";
    } catch {
      // Invalid custom endpoint falls through to browser voice if available.
    }
  }
  if (hasBrowserSTT() || hasBrowserTTS()) return "browser";
  return null;
}

interface TtsOptions {
  origin: string;
  token: string;
  text: string;
  voiceId?: string;
  signal?: AbortSignal;
}

export async function fetchAirunnerVoices(
  origin: string,
  token: string,
  kind: "stt" | "tts",
): Promise<string[]> {
  const url = `${airunnerOrigin(origin)}/api/v1/${kind}/models`;
  const headers: Record<string, string> = {};
  if (token.trim()) {
    headers.Authorization = `Bearer ${token.trim()}`;
    headers["X-AIRunner-Token"] = token.trim();
  }
  const res = await fetch(url, { headers });
  if (!res.ok) throw new Error(`Voice model list failed: ${res.status}.`);
  const json = (await res.json()) as { data?: Array<{ id?: string }> };
  return (json.data ?? []).map((m) => String(m.id ?? "")).filter(Boolean);
}

export async function transcribeWithAirunner(
  origin: string,
  token: string,
  audio: Blob,
  signal?: AbortSignal,
): Promise<string> {
  const wav = await convertAudioBlobToWav16k(audio);
  const form = new FormData();
  form.append("audio", wav, "mic.wav");
  const headers: Record<string, string> = {};
  if (token.trim()) {
    headers.Authorization = `Bearer ${token.trim()}`;
    headers["X-AIRunner-Token"] = token.trim();
  }
  const res = await fetch(
    `${airunnerOrigin(origin)}/api/v1/stt/transcribe`,
    { method: "POST", headers, body: form, signal },
  );
  if (!res.ok) throw new Error(`Transcription failed: ${res.status}.`);
  const json = (await res.json()) as { text?: string };
  return String(json.text ?? "").trim();
}

export async function synthesizeWithAirunner(
  opts: TtsOptions,
): Promise<Blob> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  if (opts.token.trim()) {
    headers.Authorization = `Bearer ${opts.token.trim()}`;
    headers["X-AIRunner-Token"] = opts.token.trim();
  }
  const res = await fetch(`${airunnerOrigin(opts.origin)}/api/v1/tts/synthesize`, {
    method: "POST",
    headers,
    signal: opts.signal,
    body: JSON.stringify({ text: opts.text, voice: opts.voiceId ?? "" }),
  });
  if (!res.ok) throw new Error(`Speech synthesis failed: ${res.status}.`);
  return await res.blob();
}

export async function transcribeWithCustomVoice(
  voiceEndpoint: string,
  token: string,
  audio: Blob,
  signal?: AbortSignal,
): Promise<string> {
  const base = validateCustomVoiceEndpoint(voiceEndpoint);
  const wav = await convertAudioBlobToWav16k(audio);
  const form = new FormData();
  form.append("file", wav, "mic.wav");
  form.append("model", "whisper-1");
  const headers: Record<string, string> = {};
  if (token.trim()) headers.Authorization = `Bearer ${token.trim()}`;
  const res = await fetch(`${base}/audio/transcriptions`, {
    method: "POST",
    headers,
    body: form,
    signal,
  });
  if (!res.ok) throw new Error(`Custom transcription failed: ${res.status}.`);
  const json = (await res.json()) as { text?: string };
  return String(json.text ?? "").trim();
}

export async function synthesizeWithCustomVoice(opts: {
  voiceEndpoint: string;
  token: string;
  text: string;
  voiceId?: string;
  signal?: AbortSignal;
}): Promise<Blob> {
  const base = validateCustomVoiceEndpoint(opts.voiceEndpoint);
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  if (opts.token.trim()) headers.Authorization = `Bearer ${opts.token.trim()}`;
  const res = await fetch(`${base}/audio/speech`, {
    method: "POST",
    headers,
    signal: opts.signal,
    body: JSON.stringify({
      model: "tts-1",
      input: opts.text,
      voice: opts.voiceId || "alloy",
      response_format: "mp3",
    }),
  });
  if (!res.ok) throw new Error(`Custom speech synthesis failed: ${res.status}.`);
  return await res.blob();
}

export function providerKindForVoice(
  kind: LocalProviderKind,
  voiceEndpoint?: string,
): string {
  if (kind === "airunner") return "airunner";
  if ((voiceEndpoint ?? "").trim()) return "custom";
  if (kind === "ollama") return "ollama-local";
  return "browser";
}

export async function transcribeForBackend(
  backend: "airunner" | "custom",
  opts: {
    engineOrigin: string;
    voiceEndpoint?: string;
    token: string;
    audio: Blob;
    signal?: AbortSignal;
  },
): Promise<string> {
  if (backend === "airunner") {
    return transcribeWithAirunner(opts.engineOrigin, opts.token, opts.audio, opts.signal);
  }
  return transcribeWithCustomVoice(
    opts.voiceEndpoint ?? "",
    opts.token,
    opts.audio,
    opts.signal,
  );
}

export async function synthesizeForBackend(
  backend: "airunner" | "custom",
  opts: {
    engineOrigin: string;
    voiceEndpoint?: string;
    token: string;
    text: string;
    voiceId?: string;
    signal?: AbortSignal;
  },
): Promise<Blob> {
  if (backend === "airunner") {
    return synthesizeWithAirunner({
      origin: opts.engineOrigin,
      token: opts.token,
      text: opts.text,
      voiceId: opts.voiceId,
      signal: opts.signal,
    });
  }
  return synthesizeWithCustomVoice({
    voiceEndpoint: opts.voiceEndpoint ?? "",
    token: opts.token,
    text: opts.text,
    voiceId: opts.voiceId,
    signal: opts.signal,
  });
}
