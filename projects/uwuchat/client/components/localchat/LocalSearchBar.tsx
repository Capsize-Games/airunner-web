import { ChevronDown, ChevronUp, Search, X } from "lucide-react";
import { useTranslation } from "react-i18next";
import styles from "./LocalChatWorkspace.module.css";

interface Props {
  query: string;
  onQueryChange: (v: string) => void;
  global: boolean;
  onGlobalChange: (v: boolean) => void;
  matchCount: number;
  activeIndex: number;
  onPrev: () => void;
  onNext: () => void;
  onClose: () => void;
}

export default function LocalSearchBar(props: Props) {
  const { t } = useTranslation();
  return (
    <div className={styles.searchBar} role="search">
      <Search size={14} aria-hidden="true" />
      <input
        className={styles.input}
        type="search"
        value={props.query}
        placeholder={t("localChat.search.placeholder")}
        aria-label={t("localChat.search.label")}
        onChange={(e) => props.onQueryChange(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            if (e.nativeEvent.isComposing) return;
            if (props.matchCount > 0) props.onNext();
          }
          if (e.key === "Escape") props.onClose();
        }}
      />
      <label className={styles.searchToggle}>
        <input
          type="checkbox"
          checked={props.global}
          onChange={(e) => props.onGlobalChange(e.target.checked)}
        />
        {t("localChat.search.global")}
      </label>
      {props.query.trim() && (
        <span className={styles.searchCount} role="status">
          {props.matchCount === 0
            ? t("localChat.search.no_results")
            : t("localChat.search.results", {
                count: props.matchCount,
                current: props.matchCount > 0 ? props.activeIndex + 1 : 0,
              })}
        </span>
      )}
      <button
        type="button"
        className={styles.ghostBtn}
        disabled={props.matchCount === 0}
        onClick={props.onPrev}
        aria-label={t("localChat.search.prev")}
      >
        <ChevronUp size={14} />
      </button>
      <button
        type="button"
        className={styles.ghostBtn}
        disabled={props.matchCount === 0}
        onClick={props.onNext}
        aria-label={t("localChat.search.next")}
      >
        <ChevronDown size={14} />
      </button>
      <button
        type="button"
        className={styles.ghostBtn}
        onClick={props.onClose}
        aria-label={t("localChat.search.close")}
      >
        <X size={14} />
      </button>
    </div>
  );
}
