import i18n from "i18next";
import { initReactI18next } from "react-i18next";

import ar from "./ar.json";
import de from "./de.json";
import en from "./en.json";
import es from "./es.json";
import fr from "./fr.json";
import hi from "./hi.json";
import id from "./id.json";
import it from "./it.json";
import ja from "./ja.json";
import ko from "./ko.json";
import nl from "./nl.json";
import pl from "./pl.json";
import pt from "./pt.json";
import ru from "./ru.json";
import tr from "./tr.json";
import zh from "./zh.json";

export const FALLBACK_LANG = "en";
export const SUPPORTED_LANGS = [
  "ar",
  "de",
  "en",
  "es",
  "fr",
  "hi",
  "id",
  "it",
  "ja",
  "ko",
  "nl",
  "pl",
  "pt",
  "ru",
  "tr",
  "zh",
] as const;
export const RTL_LANGS = new Set<string>(["ar"]);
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
    document.documentElement.dir = RTL_LANGS.has(lng) ? "rtl" : "ltr";
  }
}

// Initialize synchronously at module load time (inline resources require no
// async backend, so init completes before any React rendering).
i18n.use(initReactI18next).init({
  resources: {
    ar: { translation: ar },
    de: { translation: de },
    en: { translation: en },
    es: { translation: es },
    fr: { translation: fr },
    hi: { translation: hi },
    id: { translation: id },
    it: { translation: it },
    ja: { translation: ja },
    ko: { translation: ko },
    nl: { translation: nl },
    pl: { translation: pl },
    pt: { translation: pt },
    ru: { translation: ru },
    tr: { translation: tr },
    zh: { translation: zh },
  },
  lng: initialLng,
  fallbackLng: FALLBACK_LANG,
  interpolation: { escapeValue: false },
});

syncDocumentLang(initialLng);
i18n.on("languageChanged", syncDocumentLang);

export default i18n;
