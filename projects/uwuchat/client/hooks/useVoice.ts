import { useCallback, useEffect, useRef, useState } from "react";
import {
  hasBrowserSTT,
  hasBrowserTTS,
  synthesizeWithAirunner,
  transcribeWithAirunner,
} from "../local_workspace/voice";
import type { VoiceState } from "../local_workspace/types";

interface UseVoiceParams {
  providerKind: string;
  engineOrigin: string;
  token: string;
  voiceId?: string;
  autoRead: boolean;
}

function pickSpeechRecognition(): (new () => {
  start(): void;
  stop(): void;
  abort(): void;
  onresult: ((e: unknown) => void) | null;
  onerror: ((e: unknown) => void) | null;
  onend: (() => void) | null;
  lang: string;
  interimResults: boolean;
}) | null {
  if (typeof window === "undefined") return null;
  const w = window as unknown as Record<string, unknown>;
  const ctor =
    (w.SpeechRecognition as unknown) ??
    (w.webkitSpeechRecognition as unknown);
  if (typeof ctor !== "function") return null;
  return ctor as never;
}

export function useVoice(params: UseVoiceParams) {
  const { providerKind, engineOrigin, token, voiceId, autoRead } = params;
  const [state, setState] = useState<VoiceState>("idle");
  const [supported, setSupported] = useState({ stt: false, tts: false });
  const [lastError, setLastError] = useState("");
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const objectUrlRef = useRef<string | null>(null);
  const recogRef = useRef<{ stop(): void; abort(): void } | null>(null);

  useEffect(() => {
    setSupported({
      stt: providerKind === "airunner" || hasBrowserSTT(),
      tts: providerKind === "airunner" || hasBrowserTTS(),
    });
  }, [providerKind]);

  const revokePlayback = useCallback(() => {
    if (objectUrlRef.current) {
      try {
        URL.revokeObjectURL(objectUrlRef.current);
      } catch {
        // Ignore revoke failures.
      }
      objectUrlRef.current = null;
    }
    audioRef.current?.pause();
    audioRef.current = null;
  }, []);

  const stop = useCallback(() => {
    try {
      recogRef.current?.stop();
    } catch {
      // Ignore stop failures.
    }
    recogRef.current = null;
    revokePlayback();
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      try {
        window.speechSynthesis.cancel();
      } catch {
        // Ignore cancel failures.
      }
    }
    setState("idle");
  }, [revokePlayback]);

  useEffect(() => stop, [stop]);

  const transcribeBlob = useCallback(
    async (audio: Blob, signal?: AbortSignal): Promise<string> => {
      setState("thinking");
      setLastError("");
      try {
        if (providerKind === "airunner") {
          const text = await transcribeWithAirunner(
            engineOrigin,
            token,
            audio,
            signal,
          );
          setState("idle");
          return text;
        }
        throw new Error("browser-stt");
      } catch (err) {
        setState("idle");
        if (err instanceof Error && err.message !== "browser-stt") {
          setLastError(err.message);
        }
        throw err;
      }
    },
    [engineOrigin, providerKind, token],
  );

  const listenOnce = useCallback(
    (onText: (text: string) => void, lang = "en-US") => {
      const Ctor = pickSpeechRecognition();
      if (!Ctor) {
        setLastError("browser-voice-missing");
        return;
      }
      stop();
      setState("listening");
      const recog = new Ctor();
      recog.lang = lang;
      recog.interimResults = false;
      recog.onresult = (e: unknown) => {
        const evt = e as {
          results?: Array<Array<{ transcript?: string }>>;
        };
        const text = evt.results?.[0]?.[0]?.transcript ?? "";
        setState("idle");
        if (text.trim()) onText(text.trim());
      };
      recog.onerror = () => {
        setState("idle");
        setLastError("mic-denied");
      };
      recog.onend = () => setState((s) => (s === "listening" ? "idle" : s));
      recogRef.current = recog;
      try {
        recog.start();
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
      setState("thinking");
      setLastError("");
      try {
        if (providerKind === "airunner") {
          const blob = await synthesizeWithAirunner({
            origin: engineOrigin,
            token,
            text: clean.slice(0, 2000),
            voiceId,
            signal,
          });
          const url = URL.createObjectURL(blob);
          objectUrlRef.current = url;
          const audio = new Audio(url);
          audioRef.current = audio;
          setState("speaking");
          audio.onended = () => {
            revokePlayback();
            setState("idle");
          };
          audio.onerror = () => {
            revokePlayback();
            setState("idle");
            setLastError("tts-failed");
          };
          await audio.play();
          return;
        }
        if (hasBrowserTTS()) {
          const utter = new SpeechSynthesisUtterance(clean.slice(0, 2000));
          setState("speaking");
          utter.onend = () => setState("idle");
          utter.onerror = () => {
            setState("idle");
            setLastError("tts-failed");
          };
          window.speechSynthesis.speak(utter);
          return;
        }
        setState("idle");
        setLastError("browser-voice-missing");
      } catch {
        setState("idle");
        setLastError("tts-failed");
      }
    },
    [engineOrigin, providerKind, revokePlayback, stop, token, voiceId],
  );

  return {
    state,
    supported,
    lastError,
    autoRead,
    stop,
    speak,
    transcribeBlob,
    listenOnce,
    clearError: () => setLastError(""),
  };
}
