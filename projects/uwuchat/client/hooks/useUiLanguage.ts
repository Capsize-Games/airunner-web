import { useCallback, useEffect, useState } from "react";
import i18n, {
  FALLBACK_LANG,
  SUPPORTED_LANGS,
  UI_LANG_STORAGE_KEY,
} from "../i18n";

type SupportedLang = (typeof SUPPORTED_LANGS)[number];

function isSupported(value: string): value is SupportedLang {
  return (SUPPORTED_LANGS as readonly string[]).includes(value);
}

function normalizeLang(value: string | undefined): SupportedLang {
  const short = (value ?? "").slice(0, 2).toLowerCase();
  if (isSupported(short)) return short;
  try {
    const saved = localStorage.getItem(UI_LANG_STORAGE_KEY);
    if (saved && isSupported(saved)) return saved;
  } catch {
    /* localStorage unavailable */
  }
  return FALLBACK_LANG as SupportedLang;
}

/**
 * Drives and mirrors the active GUI language across both public pages
 * and the zero-account local chat workspace.
 */
export function useUiLanguage() {
  const [language, setLanguageState] = useState<SupportedLang>(() =>
    normalizeLang(i18n.resolvedLanguage || i18n.language),
  );

  useEffect(() => {
    const handleChanged = (next: string) => {
      const normalized = normalizeLang(next);
      setLanguageState(normalized);
    };
    i18n.on("languageChanged", handleChanged);
    return () => {
      i18n.off("languageChanged", handleChanged);
    };
  }, []);

  const setLanguage = useCallback((value: string) => {
    if (!isSupported(value)) return;
    setLanguageState(value);
    try {
      localStorage.setItem(UI_LANG_STORAGE_KEY, value);
    } catch {
      /* localStorage unavailable */
    }
    i18n.changeLanguage(value).catch(() => {});
  }, []);

  return { language, setLanguage };
}
