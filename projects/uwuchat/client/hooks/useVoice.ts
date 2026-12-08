import { useCallback, useEffect, useRef, useState } from "react";
import {
  hasBrowserSTT,
  hasBrowserTTS,
  resolveVoiceBackend,
  synthesizeForBackend,
  transcribeForBackend,
  type VoiceBackendKind,
} from "../local_workspace/voice";
import {
  classifyVoiceHttpError,
  linkAbortSignal,
  stopMediaStream,
  type VoiceErrorCode,
} from "../local_workspace/voiceAudio";
import {
  MAX_VOICE_RECORD_MS,
  openMicRecorder,
  playAudioBlob,
  speakBrowserTts,
  startBrowserRecognition,
} from "../local_workspace/voiceCapture";
import type { VoiceState } from "../local_workspace/types";

export type { VoiceErrorCode };

interface UseVoiceParams {
  providerKind: string;
  engineOrigin: string;
  token: string;
  voiceId?: string;
  autoRead: boolean;
  voiceEndpoint?: string;
}

export function useVoice(params: UseVoiceParams) {
  const { providerKind, engineOrigin, token, voiceId, autoRead, voiceEndpoint } = params;
  const [state, setState] = useState<VoiceState>("idle");
  const [supported, setSupported] = useState({ stt: false, tts: false });
  const [lastError, setLastError] = useState<VoiceErrorCode>("");
  const [activeBackend, setActiveBackend] = useState<VoiceBackendKind | null>(() =>
    resolveVoiceBackend(providerKind, voiceEndpoint),
  );

  const audioRef = useRef<HTMLAudioElement | null>(null);
  const objectUrlRef = useRef<string | null>(null);
  const recogRef = useRef<{ stop(): void; abort(): void } | null>(null);
  const httpAbortRef = useRef<AbortController | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const maxTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const recCancelledRef = useRef(false);
  const recDoneRef = useRef<Promise<string> | null>(null);

  useEffect(() => {
    const resolved = resolveVoiceBackend(providerKind, voiceEndpoint);
    const hasHttp = resolved === "airunner" || resolved === "custom";
    setActiveBackend(resolved);
    setSupported({ stt: hasHttp || hasBrowserSTT(), tts: hasHttp || hasBrowserTTS() });
  }, [providerKind, voiceEndpoint]);

  const revokePlayback = useCallback(() => {
    if (objectUrlRef.current) {
      try { URL.revokeObjectURL(objectUrlRef.current); } catch { /* ignore */ }
      objectUrlRef.current = null;
    }
    audioRef.current?.pause();
    audioRef.current = null;
  }, []);

  const clearRec = useCallback(() => {
    if (maxTimerRef.current !== null) clearTimeout(maxTimerRef.current);
    maxTimerRef.current = null;
    recorderRef.current = null;
    streamRef.current = null;
  }, []);

  const stop = useCallback(() => {
    httpAbortRef.current?.abort();
    httpAbortRef.current = null;
    recCancelledRef.current = true;
    if (recorderRef.current && recorderRef.current.state !== "inactive") {
      try { recorderRef.current.stop(); } catch { /* ignore */ }
    }
    stopMediaStream(streamRef.current);
    clearRec();
    try { recogRef.current?.stop(); } catch { /* ignore */ }
    recogRef.current = null;
    revokePlayback();
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      try { window.speechSynthesis.cancel(); } catch { /* ignore */ }
    }
    setState("idle");
  }, [clearRec, revokePlayback]);

  useEffect(() => stop, [stop]);

  const transcribeBlob = useCallback(
    async (audio: Blob, signal?: AbortSignal): Promise<string> => {
      const backend = resolveVoiceBackend(providerKind, voiceEndpoint);
      const { controller, detach } = linkAbortSignal(signal);
      httpAbortRef.current = controller;
      setState("thinking");
      setLastError("");
      try {
        if (backend !== "airunner" && backend !== "custom") {
          setLastError("browser-voice-missing");
          throw new Error("browser-voice-missing");
        }
        setActiveBackend(backend);
        const text = await transcribeForBackend(backend, {
          engineOrigin, voiceEndpoint, token, audio, signal: controller.signal,
        });
        if (!text.trim()) setLastError("empty-transcript");
        setState("idle");
        return text;
      } catch (err) {
        setState("idle");
        if (controller.signal.aborted) throw err;
        if (err instanceof Error && err.message === "browser-voice-missing") throw err;
        setLastError(classifyVoiceHttpError(err, "stt-failed"));
        throw err;
      } finally {
        detach();
        if (httpAbortRef.current === controller) httpAbortRef.current = null;
      }
    },
    [engineOrigin, providerKind, token, voiceEndpoint],
  );

  const startMicRecording = useCallback(
    async (onTranscript?: (text: string) => void): Promise<void> => {
      stop();
      setLastError("");
      recCancelledRef.current = false;
      const opened = await openMicRecorder({
        onStarted: (rec, stream) => {
          recorderRef.current = rec;
          streamRef.current = stream;
          setState("listening");
          maxTimerRef.current = setTimeout(() => {
            if (rec.state !== "inactive") rec.stop();
          }, MAX_VOICE_RECORD_MS);
        },
        onAudioReady: async (wav) => {
          clearRec();
          const text = await transcribeBlob(wav);
          if (text.trim()) onTranscript?.(text.trim());
          return text;
        },
        onCancelled: () => { clearRec(); setState("idle"); },
        isCancelled: () => recCancelledRef.current,
        onError: (code) => { setState("idle"); setLastError(code); },
      });
      recDoneRef.current = opened?.done ?? null;
    },
    [clearRec, stop, transcribeBlob],
  );

  const stopMicRecording = useCallback(async (): Promise<string> => {
    if (maxTimerRef.current !== null) clearTimeout(maxTimerRef.current);
    maxTimerRef.current = null;
    const rec = recorderRef.current;
    const pending = recDoneRef.current;
    if (rec && rec.state !== "inactive") {
      try { rec.stop(); } catch { /* ignore */ }
    }
    return pending ? await pending : "";
  }, []);

  const listenOnce = useCallback(
    (onText: (text: string) => void, lang = "en-US") => {
      stop();
      setActiveBackend("browser");
      setState("listening");
      try {
        const recog = startBrowserRecognition({
          lang,
          onText: (txt) => { setState("idle"); onText(txt); },
          onEmpty: () => { setState("idle"); setLastError("empty-transcript"); },
          onError: () => { setState("idle"); setLastError("mic-denied"); },
          onEnd: () => setState((s) => (s === "listening" ? "idle" : s)),
        });
        if (!recog) { setState("idle"); setLastError("browser-voice-missing"); return; }
        recogRef.current = recog;
      } catch {
        setState("idle");
        setLastError("mic-denied");
      }
    },
    [stop],
  );

  const speak = useCallback(
    async (text: string, signal?: AbortSignal) => {
      const clean = text.trim();
      if (!clean) return;
      stop();
      const backend = resolveVoiceBackend(providerKind, voiceEndpoint);
      const { controller, detach } = linkAbortSignal(signal);
      httpAbortRef.current = controller;
      setState("thinking");
      setLastError("");
      try {
        if (backend === "airunner" || backend === "custom") {
          setActiveBackend(backend);
          const blob = await synthesizeForBackend(backend, {
            engineOrigin, voiceEndpoint, token,
            text: clean.slice(0, 2000), voiceId, signal: controller.signal,
          });
          if (controller.signal.aborted) { setState("idle"); return; }
          setState("speaking");
          await playAudioBlob({
            blob,
            onStart: (audio, url) => { objectUrlRef.current = url; audioRef.current = audio; },
            onEnd: () => { revokePlayback(); setState("idle"); },
            onError: () => { revokePlayback(); setState("idle"); setLastError("tts-failed"); },
          });
          return;
        }
        if (hasBrowserTTS()) {
          setActiveBackend("browser");
          setState("speaking");
          speakBrowserTts({
            text: clean.slice(0, 2000),
            onEnd: () => setState("idle"),
            onError: () => { setState("idle"); setLastError("tts-failed"); },
          });
          return;
        }
        setState("idle");
        setLastError("browser-voice-missing");
      } catch (err) {
        revokePlayback();
        setState("idle");
        if (!controller.signal.aborted) setLastError(classifyVoiceHttpError(err, "tts-failed"));
      } finally {
        detach();
        if (httpAbortRef.current === controller) httpAbortRef.current = null;
      }
    },
    [engineOrigin, providerKind, revokePlayback, stop, token, voiceEndpoint, voiceId],
  );

  return {
    state, supported, lastError, activeBackend, autoRead,
    stop, speak, transcribeBlob, startMicRecording, stopMicRecording, listenOnce,
    clearError: () => setLastError(""),
  };
}
