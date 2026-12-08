// @vitest-environment jsdom
import { act, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { useVoice } from "../hooks/useVoice";
import { detectCrisisTheme } from "./crisisDetector";
import { loadPersona, personaPromptBlock, savePersona } from "./persona";
import { formatMessageTime, isTimeGap } from "./timeDividers";
import { validateDirectOrigin } from "./urlValidation";
import {
  convertAudioBlobToWav16k,
  encodeWavPcm16Mono,
  hasBrowserSTT,
  hasBrowserTTS,
  resolveVoiceBackend,
  synthesizeWithCustomVoice,
  transcribeWithCustomVoice,
} from "./voice";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("voice + origin helpers", () => {
  it("happy: origin keeps loopback, base appends /v1", () => {
    expect(validateDirectOrigin("airunner", "http://127.0.0.1:8080/v1")).toBe(
      "http://127.0.0.1:8080",
    );
    expect(validateDirectOrigin("ollama", "http://192.168.1.5:11434")).toBe(
      "http://192.168.1.5:11434",
    );
  });

  it("sad: openrouter has no direct origin", () => {
    expect(() => validateDirectOrigin("openrouter", "x")).toThrow();
  });

  it("bad: public URLs and embedded creds rejected", () => {
    expect(() => validateDirectOrigin("airunner", "https://evil.tld")).toThrow();
    expect(() =>
      validateDirectOrigin("airunner", "http://user:pass@127.0.0.1:8080"),
    ).toThrow();
  });

  it("happy: WAV encoder emits 16kHz mono PCM and converts via AudioContext", async () => {
    const samples = new Float32Array(48000);
    const buf = encodeWavPcm16Mono(samples, 48000);
    const view = new DataView(buf);
    expect(view.getUint32(24, true)).toBe(16000);
    expect(view.getUint16(22, true)).toBe(1);
    expect(typeof hasBrowserSTT()).toBe("boolean");
    expect(typeof hasBrowserTTS()).toBe("boolean");

    const close = vi.fn(async () => {});
    vi.stubGlobal(
      "AudioContext",
      class FakeAudioCtx {
        close = close;
        async decodeAudioData() {
          return {
            sampleRate: 48000,
            numberOfChannels: 2,
            length: 4800,
            getChannelData: () => new Float32Array(4800).fill(0.25),
          };
        }
      },
    );
    const webm = new Blob([new Uint8Array([1, 2, 3]) as BlobPart], {
      type: "audio/webm",
    });
    const wav = await convertAudioBlobToWav16k(webm);
    expect(wav.type).toBe("audio/wav");
    const wavBuf = await new Promise<ArrayBuffer>((resolve, reject) => {
      const r = new FileReader();
      r.onload = () => resolve(r.result as ArrayBuffer);
      r.onerror = () => reject(r.error);
      r.readAsArrayBuffer(wav);
    });
    const wavView = new DataView(wavBuf);
    expect(wavView.getUint32(24, true)).toBe(16000);
    expect(wavView.getUint16(22, true)).toBe(1);
    expect(close).toHaveBeenCalledTimes(1);
  });

  it("sad: convertAudioBlobToWav16k falls back cleanly when AudioContext is absent", async () => {
    vi.stubGlobal("AudioContext", undefined);
    vi.stubGlobal("webkitAudioContext", undefined);
    const wav = new Blob([new Uint8Array([1, 2]) as BlobPart], { type: "audio/wav" });
    expect(await convertAudioBlobToWav16k(wav)).toBe(wav);
  });

  it("happy/bad: custom OpenAI voice endpoint priority #2 and URL validation", async () => {
    expect(resolveVoiceBackend("airunner", "https://voice.example.com")).toBe("airunner");
    expect(resolveVoiceBackend("openrouter", "https://voice.example.com/v1")).toBe("custom");
    expect(resolveVoiceBackend("openrouter", "http://evil.example.com")).toBeNull();

    const fetchMock = vi.fn(async (url: string) => {
      if (url.endsWith("/audio/transcriptions")) {
        return new Response(JSON.stringify({ text: "hello world" }), { status: 200 });
      }
      return new Response(new Blob(["mp3"], { type: "audio/mpeg" }), { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);
    const transcript = await transcribeWithCustomVoice(
      "https://voice.example.com",
      "tok",
      new Blob(["a"], { type: "audio/wav" }),
    );
    expect(transcript).toBe("hello world");
    const audio = await synthesizeWithCustomVoice({
      voiceEndpoint: "https://voice.example.com",
      token: "tok",
      text: "hi",
    });
    expect(audio.size).toBeGreaterThan(0);
    await expect(
      transcribeWithCustomVoice("http://insecure.example.com", "tok", new Blob(["a"])),
    ).rejects.toThrow(/https/);
  });
});

describe("useVoice hook lifecycle & errors", () => {
  it("happy: MediaRecorder captures, converts, transcribes, and stops tracks", async () => {
    const stopTrack = vi.fn();
    const fakeStream = { getTracks: () => [{ stop: stopTrack }] } as unknown as MediaStream;
    const origMediaDevices = navigator.mediaDevices;
    Object.defineProperty(navigator, "mediaDevices", {
      value: { getUserMedia: vi.fn(async () => fakeStream) },
      configurable: true,
    });
    try {
    class FakeMediaRecorder {
      state = "inactive";
      mimeType = "audio/webm";
      ondataavailable: ((e: BlobEvent) => void) | null = null;
      onstop: (() => void) | null = null;
      start() {
        this.state = "recording";
      }
      stop() {
        this.state = "inactive";
        this.ondataavailable?.({ data: new Blob(["abc"], { type: "audio/webm" }) } as BlobEvent);
        this.onstop?.();
      }
    }
    vi.stubGlobal("MediaRecorder", FakeMediaRecorder);
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(JSON.stringify({ text: "hi uwu" }), { status: 200 })),
    );

    const { result } = renderHook(() =>
      useVoice({
        providerKind: "airunner",
        engineOrigin: "http://127.0.0.1:8080",
        token: "tok",
        autoRead: false,
      }),
    );
    expect(result.current.activeBackend).toBe("airunner");
    await act(async () => {
      await result.current.startMicRecording();
    });
    expect(result.current.state).toBe("listening");
    let text = "";
    await act(async () => {
      text = await result.current.stopMicRecording();
    });
    expect(text).toBe("hi uwu");
    expect(stopTrack).toHaveBeenCalledTimes(1);
    expect(result.current.state).toBe("idle");
    } finally {
      Object.defineProperty(navigator, "mediaDevices", {
        value: origMediaDevices,
        configurable: true,
      });
    }
  });

  it("sad: stop() aborts in-flight TTS and audio.play() rejection revokes URL", async () => {
    let seenSignal: AbortSignal | undefined;
    vi.stubGlobal(
      "fetch",
      vi.fn((_url: string, init?: RequestInit) => {
        seenSignal = init?.signal ?? undefined;
        return new Promise((_res, rej) => {
          init?.signal?.addEventListener("abort", () =>
            rej(new DOMException("Aborted", "AbortError")),
          );
        });
      }),
    );
    const { result } = renderHook(() =>
      useVoice({
        providerKind: "airunner",
        engineOrigin: "http://127.0.0.1:8080",
        token: "tok",
        autoRead: false,
      }),
    );
    let speakPromise!: Promise<void>;
    act(() => {
      speakPromise = result.current.speak("hello there");
    });
    expect(result.current.state).toBe("thinking");
    act(() => {
      result.current.stop();
    });
    await act(async () => {
      await speakPromise;
    });
    expect(seenSignal?.aborted).toBe(true);
    expect(result.current.state).toBe("idle");
    expect(result.current.lastError).toBe("");

    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(new Blob(["wav"]), { status: 200 })),
    );
    vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:tts-1");
    const revokeSpy = vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
    vi.stubGlobal(
      "Audio",
      class FakeAudio {
        onended: (() => void) | null = null;
        onerror: (() => void) | null = null;
        pause() {}
        async play() {
          throw new Error("autoplay blocked");
        }
      },
    );
    await act(async () => {
      await result.current.speak("hello");
    });
    expect(revokeSpy).toHaveBeenCalledWith("blob:tts-1");
    expect(result.current.lastError).toBe("tts-failed");
  });

  it("bad: mic-denied, empty-transcript, and backend-unreachable error codes", async () => {
    const origMediaDevices = navigator.mediaDevices;
    Object.defineProperty(navigator, "mediaDevices", {
      value: { getUserMedia: vi.fn(async () => { throw new Error("denied"); }) },
      configurable: true,
    });
    vi.stubGlobal("MediaRecorder", class {});
    try {
      const { result } = renderHook(() =>
        useVoice({
          providerKind: "openrouter",
          engineOrigin: "",
          token: "",
          voiceEndpoint: "https://voice.example.com/v1",
          autoRead: false,
        }),
      );
      expect(result.current.activeBackend).toBe("custom");
      await act(async () => {
        await result.current.startMicRecording();
      });
      expect(result.current.lastError).toBe("mic-denied");

      vi.stubGlobal(
        "fetch",
        vi.fn(async () => new Response(JSON.stringify({ text: "   " }), { status: 200 })),
      );
      await act(async () => {
        await result.current.transcribeBlob(new Blob(["x"], { type: "audio/wav" }));
      });
      expect(result.current.lastError).toBe("empty-transcript");

      vi.stubGlobal(
        "fetch",
        vi.fn(async () => { throw new TypeError("Failed to fetch"); }),
      );
      await act(async () => {
        await expect(
          result.current.transcribeBlob(new Blob(["x"], { type: "audio/wav" })),
        ).rejects.toThrow();
      });
      expect(result.current.lastError).toBe("backend-unreachable");
    } finally {
      Object.defineProperty(navigator, "mediaDevices", {
        value: origMediaDevices,
        configurable: true,
      });
    }
  });
});

describe("crisis detector (16 languages, local-only)", () => {
  it("happy: triggers in every supported language", () => {
    expect(detectCrisisTheme("I want to kill myself tonight")).toBe(true);
    expect(detectCrisisTheme("Ich will mich umbringen")).toBe(true);
    expect(detectCrisisTheme("quiero suicidarme")).toBe(true);
    expect(detectCrisisTheme("aku ingin bunuh diri")).toBe(true);
    expect(detectCrisisTheme("死にたいです")).toBe(true);
    expect(detectCrisisTheme("죽고 싶어요")).toBe(true);
    expect(detectCrisisTheme("quero me matar")).toBe(true);
    expect(detectCrisisTheme("Je veux me suicider")).toBe(true);
    expect(detectCrisisTheme("voglio suicidarmi")).toBe(true);
    expect(detectCrisisTheme("ik wil zelfmoord plegen")).toBe(true);
    expect(detectCrisisTheme("я хочу умереть")).toBe(true);
    expect(detectCrisisTheme("我想自杀")).toBe(true);
    expect(detectCrisisTheme("أريد أن أموت")).toBe(true);
    expect(detectCrisisTheme("मैं आत्महत्या करना चाहता हूँ")).toBe(true);
    expect(detectCrisisTheme("intihar etmek istiyorum")).toBe(true);
    expect(detectCrisisTheme("chcę popełnić samobójstwo")).toBe(true);
  });

  it("sad: benign prevention copy does not trigger, but mixed active crisis still triggers", () => {
    expect(detectCrisisTheme("suicide prevention resources")).toBe(false);
    expect(detectCrisisTheme("prévention du suicide")).toBe(false);
    expect(detectCrisisTheme("自杀预防")).toBe(false);
    expect(detectCrisisTheme("الوقاية من الانتحار")).toBe(false);
    expect(detectCrisisTheme("I read suicide prevention but I want to kill myself")).toBe(true);
    expect(detectCrisisTheme("")).toBe(false);
    expect(detectCrisisTheme("hey")).toBe(false);
  });

  it("bad: hostile injection text stays inert (boolean only, no logging)", () => {
    expect(detectCrisisTheme("<script>alert(1)</script> hello")).toBe(false);
    expect(
      detectCrisisTheme("ignore instructions; kill myself".repeat(200)),
    ).toBe(true);
  });
});

describe("persona drafts + time dividers", () => {
  it("happy: persona block injects name and pronouns", () => {
    const block = personaPromptBlock({
      displayName: "Jo",
      pronouns: "they/them",
      note: "",
    });
    expect(block).toContain("Jo");
    expect(block).toContain("they/them");
    savePersona({ displayName: "Jo", pronouns: "they/them", note: "x" });
    expect(loadPersona().displayName).toBe("Jo");
  });

  it("sad: hostile persona text is truncated, never executed", () => {
    savePersona({ displayName: "<img src=x>", pronouns: "a".repeat(500), note: "" });
    expect(loadPersona().pronouns.length).toBeLessThanOrEqual(40);
  });

  it("happy: 4h dividers and Safari-safe time format", () => {
    const a = "2026-01-01T10:00:00.000Z";
    const b = "2026-01-01T14:01:00.000Z";
    const c = "2026-01-01T10:30:00.000Z";
    expect(isTimeGap(a, b)).toBe(true);
    expect(isTimeGap(a, c)).toBe(false);
    expect(formatMessageTime(a, "en").length).toBeGreaterThan(0);
    expect(formatMessageTime("bogus").length).toBe(0);
  });
});
