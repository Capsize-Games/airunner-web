import { validateDirectOrigin } from "./urlValidation";
import type { LocalProviderKind, VoiceState } from "./types";

export type { VoiceState };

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

export function encodeWavPcm16Mono(
  samples: Float32Array,
  sampleRate: number,
): ArrayBuffer {
  const targetRate = 16000;
  const ratio = sampleRate / targetRate;
  const outLen = Math.max(1, Math.floor(samples.length / ratio));
  const data = new Int16Array(outLen);
  for (let i = 0; i < outLen; i += 1) {
    const src = samples[Math.min(samples.length - 1, Math.floor(i * ratio))];
    const clamped = Math.max(-1, Math.min(1, src));
    data[i] = clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff;
  }
  const buffer = new ArrayBuffer(44 + outLen * 2);
  const view = new DataView(buffer);
  writeAscii(view, 0, "RIFF");
  view.setUint32(4, 36 + outLen * 2, true);
  writeAscii(view, 8, "WAVE");
  writeAscii(view, 12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, targetRate, true);
  view.setUint32(28, targetRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeAscii(view, 36, "data");
  view.setUint32(40, outLen * 2, true);
  for (let i = 0; i < outLen; i += 1) {
    view.setInt16(44 + i * 2, data[i], true);
  }
  return buffer;
}

function writeAscii(view: DataView, offset: number, text: string): void {
  for (let i = 0; i < text.length; i += 1) {
    view.setUint8(offset + i, text.charCodeAt(i));
  }
}

export function wavBufferToBlob(buffer: ArrayBuffer): Blob {
  return new Blob([buffer], { type: "audio/wav" });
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
  const form = new FormData();
  form.append("audio", audio, "mic.wav");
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

export function providerKindForVoice(kind: LocalProviderKind): string {
  if (kind === "airunner") return "airunner";
  if (kind === "ollama") return "ollama-local";
  return "browser";
}
