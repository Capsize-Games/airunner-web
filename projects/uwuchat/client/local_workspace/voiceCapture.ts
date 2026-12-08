/**
 * Browser MediaRecorder capture, SpeechRecognition, and audio playback
 * primitives used by `useVoice` (issue #19).
 */

import {
  convertAudioBlobToWav16k,
  stopMediaStream,
  type VoiceErrorCode,
} from "./voiceAudio";

export const MAX_VOICE_RECORD_MS = 15_000;

export type RecognitionInstance = {
  start(): void;
  stop(): void;
  abort(): void;
  onresult: ((e: unknown) => void) | null;
  onerror: ((e: unknown) => void) | null;
  onend: (() => void) | null;
  lang: string;
  interimResults: boolean;
};

export function pickSpeechRecognition(): (new () => RecognitionInstance) | null {
  if (typeof window === "undefined") return null;
  const w = window as unknown as Record<string, unknown>;
  const ctor = w.SpeechRecognition ?? w.webkitSpeechRecognition;
  return typeof ctor === "function" ? (ctor as never) : null;
}

export async function openMicRecorder(opts: {
  onStarted: (rec: MediaRecorder, stream: MediaStream) => void;
  onAudioReady: (wav: Blob) => Promise<string>;
  onCancelled: () => void;
  isCancelled: () => boolean;
  onError: (code: VoiceErrorCode) => void;
}): Promise<{ done: Promise<string> } | null> {
  if (
    typeof navigator === "undefined" ||
    !navigator.mediaDevices?.getUserMedia ||
    typeof MediaRecorder === "undefined"
  ) {
    opts.onError("browser-voice-missing");
    return null;
  }
  let stream: MediaStream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch {
    opts.onError("mic-denied");
    return null;
  }
  let recorder: MediaRecorder;
  try {
    recorder = new MediaRecorder(stream);
  } catch {
    stopMediaStream(stream);
    opts.onError("browser-voice-missing");
    return null;
  }
  const chunks: BlobPart[] = [];
  recorder.ondataavailable = (e: BlobEvent) => {
    if (e.data?.size > 0) chunks.push(e.data);
  };
  const done = new Promise<string>((resolve) => {
    recorder.onstop = async () => {
      stopMediaStream(stream);
      if (opts.isCancelled()) {
        opts.onCancelled();
        resolve("");
        return;
      }
      try {
        const raw = new Blob(chunks, {
          type: recorder.mimeType || "audio/webm",
        });
        const wav = await convertAudioBlobToWav16k(raw);
        resolve(await opts.onAudioReady(wav));
      } catch {
        resolve("");
      }
    };
  });
  opts.onStarted(recorder, stream);
  recorder.start();
  return { done };
}

export async function playAudioBlob(opts: {
  blob: Blob;
  onStart: (audio: HTMLAudioElement, url: string) => void;
  onEnd: () => void;
  onError: () => void;
}): Promise<void> {
  const url = URL.createObjectURL(opts.blob);
  const audio = new Audio(url);
  opts.onStart(audio, url);
  audio.onended = opts.onEnd;
  audio.onerror = opts.onError;
  await audio.play();
}

export function speakBrowserTts(opts: {
  text: string;
  onEnd: () => void;
  onError: () => void;
}): void {
  const utter = new SpeechSynthesisUtterance(opts.text);
  utter.onend = opts.onEnd;
  utter.onerror = opts.onError;
  window.speechSynthesis.speak(utter);
}

export function startBrowserRecognition(opts: {
  lang: string;
  onText: (text: string) => void;
  onEmpty: () => void;
  onError: () => void;
  onEnd: () => void;
}): RecognitionInstance | null {
  const Ctor = pickSpeechRecognition();
  if (!Ctor) return null;
  const recog = new Ctor();
  recog.lang = opts.lang;
  recog.interimResults = false;
  recog.onresult = (e: unknown) => {
    const evt = e as { results?: Array<Array<{ transcript?: string }>> };
    const text = (evt.results?.[0]?.[0]?.transcript ?? "").trim();
    if (text) opts.onText(text);
    else opts.onEmpty();
  };
  recog.onerror = opts.onError;
  recog.onend = opts.onEnd;
  recog.start();
  return recog;
}
