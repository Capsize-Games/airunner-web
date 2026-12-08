// @vitest-environment jsdom
import { describe, expect, it } from "vitest";
import de from "../i18n/de.json";
import en from "../i18n/en.json";
import es from "../i18n/es.json";
import id from "../i18n/id.json";
import ja from "../i18n/ja.json";
import ko from "../i18n/ko.json";
import pt from "../i18n/pt.json";

const LOCALES: Record<string, Record<string, unknown>> = {
  en: en as Record<string, unknown>,
  de: de as Record<string, unknown>,
  es: es as Record<string, unknown>,
  id: id as Record<string, unknown>,
  ja: ja as Record<string, unknown>,
  ko: ko as Record<string, unknown>,
  pt: pt as Record<string, unknown>,
};

function getPath(root: unknown, path: string): unknown {
  return path.split(".").reduce<unknown>(
    (acc, key) => (acc as Record<string, unknown>)?.[key],
    root,
  );
}

const REQUIRED = [
  "voice.mic_btn",
  "voice.stop_btn",
  "voice.play_btn",
  "voice.auto_read",
  "voice.mic_denied",
  "voice.stt_failed",
  "voice.empty_transcript",
  "voice.tts_failed",
  "attach.pick_btn",
  "attach.remove",
  "attach.rejected",
  "attach.image_alt",
  "attach.non_vision_warn",
  "art.generate_btn",
  "art.ready_note",
  "art.failed",
  "art.airunner_only",
  "ux.jump_latest",
  "ux.copy_code",
  "ux.copied",
  "ux.show_thinking",
  "ux.persona_title",
  "ux.persona_name",
  "ux.theme_btn",
  "ux.wipe_title",
  "ux.clear_title",
  "ux.clear_body",
];

describe("i18n parity (7 locales, no hardcoded English UI copy)", () => {
  it("happy: every new key exists and is non-empty in all locales", () => {
    for (const key of REQUIRED) {
      for (const [lang, bundle] of Object.entries(LOCALES)) {
        const value = getPath(
          (bundle as { localChat?: unknown }).localChat,
          key,
        );
        expect(typeof value, `${lang}:${key}`).toBe("string");
        expect(String(value).trim().length, `${lang}:${key}`).toBeGreaterThan(0);
      }
    }
  });

  it("sad: no locale silently falls back to an empty string", () => {
    for (const [lang, bundle] of Object.entries(LOCALES)) {
      const lc = (bundle as { localChat?: Record<string, unknown> }).localChat ?? {};
      for (const section of ["voice", "attach", "art", "ux"]) {
        expect(lc[section], `${lang}.localChat.${section}`).toBeTruthy();
      }
    }
  });
});
