// @vitest-environment jsdom
import { describe, expect, it } from "vitest";
import ar from "../i18n/ar.json";
import de from "../i18n/de.json";
import en from "../i18n/en.json";
import es from "../i18n/es.json";
import fr from "../i18n/fr.json";
import hi from "../i18n/hi.json";
import id from "../i18n/id.json";
import itLocale from "../i18n/it.json";
import ja from "../i18n/ja.json";
import ko from "../i18n/ko.json";
import nl from "../i18n/nl.json";
import pl from "../i18n/pl.json";
import pt from "../i18n/pt.json";
import ru from "../i18n/ru.json";
import tr from "../i18n/tr.json";
import zh from "../i18n/zh.json";

const LOCALES: Record<string, Record<string, unknown>> = {
  en: en as Record<string, unknown>,
  de: de as Record<string, unknown>,
  es: es as Record<string, unknown>,
  id: id as Record<string, unknown>,
  ja: ja as Record<string, unknown>,
  ko: ko as Record<string, unknown>,
  pt: pt as Record<string, unknown>,
  fr: fr as Record<string, unknown>,
  it: itLocale as Record<string, unknown>,
  nl: nl as Record<string, unknown>,
  ru: ru as Record<string, unknown>,
  zh: zh as Record<string, unknown>,
  ar: ar as Record<string, unknown>,
  hi: hi as Record<string, unknown>,
  tr: tr as Record<string, unknown>,
  pl: pl as Record<string, unknown>,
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
  "identity.btn",
  "identity.title",
  "identity.subtitle",
  "identity.capsize_heading",
  "identity.nostr_heading",
  "identity.close_btn",
];

const ROOT_REQUIRED = [
  "landingV2.hero_title",
  "landingV2.hero_lead",
  "landingV2.cta_android",
  "landingV2.preview.tab_android",
  "landingV2.ways.android_title",
  "landingV2.ways.local_title",
  "landingV2.ways.browser_title",
  "landingV2.limits.title",
  "publicNav.download",
  "publicNav.security",
  "localChat.identity.title",
  "dataRequest.notice_wiped",
  "settings.account.client_keys.title",
];

describe("i18n parity (16 locales, no hardcoded English UI copy)", () => {
  it("happy: every new key exists and is non-empty in all locales", () => {
    for (const key of REQUIRED) {
      for (const [lang, bundle] of Object.entries(LOCALES)) {
        const value = getPath(
          (bundle as { localChat?: unknown }).localChat,
          key,
        );
        expect(typeof value, `${lang}:localChat.${key}`).toBe("string");
        expect(String(value).trim().length, `${lang}:localChat.${key}`).toBeGreaterThan(0);
      }
    }
    for (const key of ROOT_REQUIRED) {
      for (const [lang, bundle] of Object.entries(LOCALES)) {
        const value = getPath(bundle, key);
        expect(typeof value, `${lang}:${key}`).toBe("string");
        expect(String(value).trim().length, `${lang}:${key}`).toBeGreaterThan(0);
      }
    }
  });

  it("sad: no locale silently falls back to an empty string", () => {
    for (const [lang, bundle] of Object.entries(LOCALES)) {
      const lc = (bundle as { localChat?: Record<string, unknown> }).localChat ?? {};
      for (const section of ["voice", "attach", "art", "ux", "identity"]) {
        expect(lc[section], `${lang}.localChat.${section}`).toBeTruthy();
      }
    }
  });
});
