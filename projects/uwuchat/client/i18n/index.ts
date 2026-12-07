import i18n from "i18next";
import { initReactI18next } from "react-i18next";

import de from "./de.json";
import en from "./en.json";
import es from "./es.json";
import id from "./id.json";
import ja from "./ja.json";
import ko from "./ko.json";
import pt from "./pt.json";

export const FALLBACK_LANG = "en";
export const SUPPORTED_LANGS = ["de", "en", "es", "id", "ja", "ko", "pt"] as const;
export const UI_LANG_STORAGE_KEY = "airunner_ui_lang";

type SupportedLang = (typeof SUPPORTED_LANGS)[number];

function isSupportedLang(value: string): value is SupportedLang {
  return (SUPPORTED_LANGS as readonly string[]).includes(value);
}

export function detectInitialLanguage(): SupportedLang {
  try {
    if (typeof window !== "undefined") {
      const saved = window.localStorage.getItem(UI_LANG_STORAGE_KEY);
      if (saved && isSupportedLang(saved)) return saved;
    }
    if (typeof navigator !== "undefined" && navigator.language) {
      const short = navigator.language.slice(0, 2).toLowerCase();
      if (isSupportedLang(short)) return short;
    }
  } catch {
    /* storage/navigator unavailable */
  }
  return FALLBACK_LANG;
}

const initialLng = detectInitialLanguage();

function syncDocumentLang(lng: string): void {
  if (typeof document !== "undefined") {
    document.documentElement.lang = lng;
  }
}

// Initialize synchronously at module load time (inline resources require no
// async backend, so init completes before any React rendering).
i18n.use(initReactI18next).init({
  resources: {
    de: { translation: de },
    en: { translation: en },
    es: { translation: es },
    id: { translation: id },
    ja: { translation: ja },
    ko: { translation: ko },
    pt: { translation: pt },
  },
  lng: initialLng,
  fallbackLng: FALLBACK_LANG,
  interpolation: { escapeValue: false },
});

syncDocumentLang(initialLng);
i18n.on("languageChanged", syncDocumentLang);

export default i18n;
