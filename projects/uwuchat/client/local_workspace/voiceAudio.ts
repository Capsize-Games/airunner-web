/**
 * Browser audio decoding, 16 kHz mono PCM WAV encoding, and playback helpers
 * for UwUChat voice capture/TTS (issue #19).
 */

export type VoiceErrorCode =
  | ""
  | "mic-denied"
  | "browser-voice-missing"
  | "stt-failed"
  | "tts-failed"
  | "empty-transcript"
  | "backend-unreachable";

function writeAscii(view: DataView, offset: number, text: string): void {
  for (let i = 0; i < text.length; i += 1) {
    view.setUint8(offset + i, text.charCodeAt(i));
  }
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

export function wavBufferToBlob(buffer: ArrayBuffer): Blob {
  return new Blob([buffer], { type: "audio/wav" });
}

async function readBlobBuffer(blob: Blob): Promise<ArrayBuffer> {
  if (typeof blob.arrayBuffer === "function") return blob.arrayBuffer();
  return new Promise<ArrayBuffer>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result as ArrayBuffer);
    reader.onerror = () => reject(new Error("Could not read audio blob."));
    reader.readAsArrayBuffer(blob);
  });
}

function mixDownMono(audioBuffer: AudioBuffer): Float32Array {
  const channels = audioBuffer.numberOfChannels;
  if (channels <= 1) return audioBuffer.getChannelData(0);
  const len = audioBuffer.length;
  const mono = new Float32Array(len);
  for (let ch = 0; ch < channels; ch += 1) {
    const data = audioBuffer.getChannelData(ch);
    for (let i = 0; i < len; i += 1) mono[i] += data[i] / channels;
  }
  return mono;
}

function pickAudioContextCtor(): (new () => AudioContext) | null {
  if (typeof globalThis === "undefined") return null;
  const g = globalThis as unknown as Record<string, unknown>;
  const ctor = g.AudioContext ?? g.webkitAudioContext;
  return typeof ctor === "function" ? (ctor as new () => AudioContext) : null;
}

/**
 * Decode browser mic audio (`audio/webm`, `audio/mp4`, etc.) via Web Audio
 * and re-encode as 16 kHz mono PCM WAV. Falls back cleanly when
 * `AudioContext` is absent in test/older environments.
 */
export async function convertAudioBlobToWav16k(blob: Blob): Promise<Blob> {
  const Ctor = pickAudioContextCtor();
  if (!Ctor) {
    if (blob.type === "audio/wav" || blob.type === "audio/x-wav") return blob;
    return new Blob([await readBlobBuffer(blob)], {
      type: blob.type || "audio/wav",
    });
  }
  const ctx = new Ctor();
  try {
    const raw = await readBlobBuffer(blob);
    const decoded = await new Promise<AudioBuffer>((resolve, reject) => {
      const p = ctx.decodeAudioData(raw, resolve, reject);
      if (p && typeof (p as Promise<AudioBuffer>).then === "function") {
        (p as Promise<AudioBuffer>).then(resolve, reject);
      }
    });
    const mono = mixDownMono(decoded);
    return wavBufferToBlob(encodeWavPcm16Mono(mono, decoded.sampleRate));
  } finally {
    try {
      await ctx.close();
    } catch {
      // Ignore close failures.
    }
  }
}

export function classifyVoiceHttpError(
  err: unknown,
  fallback: "stt-failed" | "tts-failed",
): VoiceErrorCode {
  const msg = err instanceof Error ? err.message : String(err);
  if (
    msg.includes("Failed to fetch") ||
    msg.includes("NetworkError") ||
    msg.includes("ECONNREFUSED")
  ) {
    return "backend-unreachable";
  }
  return fallback;
}

export function linkAbortSignal(
  external?: AbortSignal,
): { controller: AbortController; detach: () => void } {
  const controller = new AbortController();
  if (!external) return { controller, detach: () => {} };
  if (external.aborted) {
    controller.abort();
    return { controller, detach: () => {} };
  }
  const onAbort = () => controller.abort();
  external.addEventListener("abort", onAbort, { once: true });
  return {
    controller,
    detach: () => external.removeEventListener("abort", onAbort),
  };
}

export function stopMediaStream(stream: MediaStream | null): void {
  if (!stream) return;
  for (const track of stream.getTracks()) {
    try {
      track.stop();
    } catch {
      // Ignore track stop errors during teardown.
    }
  }
}
