// @vitest-environment jsdom
import { describe, expect, it } from "vitest";
import { detectCrisisTheme } from "./crisisDetector";
import { loadPersona, personaPromptBlock, savePersona } from "./persona";
import { formatMessageTime, isTimeGap } from "./timeDividers";
import { validateDirectOrigin } from "./urlValidation";
import { encodeWavPcm16Mono, hasBrowserSTT, hasBrowserTTS } from "./voice";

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

  it("happy: WAV encoder emits 16kHz mono PCM", () => {
    const samples = new Float32Array(48000);
    const buf = encodeWavPcm16Mono(samples, 48000);
    const view = new DataView(buf);
    expect(view.getUint32(24, true)).toBe(16000);
    expect(view.getUint16(22, true)).toBe(1);
    expect(typeof hasBrowserSTT()).toBe("boolean");
    expect(typeof hasBrowserTTS()).toBe("boolean");
  });
});

describe("crisis detector (7 languages, local-only)", () => {
  it("happy: triggers in every supported language", () => {
    expect(detectCrisisTheme("I want to kill myself tonight")).toBe(true);
    expect(detectCrisisTheme("Ich will mich umbringen")).toBe(true);
    expect(detectCrisisTheme("quiero suicidarme")).toBe(true);
    expect(detectCrisisTheme("aku ingin bunuh diri")).toBe(true);
    expect(detectCrisisTheme("死にたいです")).toBe(true);
    expect(detectCrisisTheme("죽고 싶어요")).toBe(true);
    expect(detectCrisisTheme("quero me matar")).toBe(true);
  });

  it("sad: benign prevention copy does not trigger", () => {
    expect(detectCrisisTheme("suicide prevention resources")).toBe(false);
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
