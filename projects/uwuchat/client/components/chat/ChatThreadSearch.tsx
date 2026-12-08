import { useEffect, useMemo, useState, type RefObject } from "react";
import { ChevronDown, ChevronUp, Search, X } from "lucide-react";
import { useTranslation } from "react-i18next";
import type { Message } from "../../types/api";

export function findThreadMatches(
  messages: readonly Message[],
  query: string,
): number[] {
  const needle = query.trim().toLowerCase();
  if (!needle) return [];
  const matches: number[] = [];
  for (let i = 0; i < messages.length; i++) {
    const text = (messages[i]?.content ?? "").toLowerCase();
    if (text.includes(needle)) {
      matches.push(i);
    }
  }
  return matches;
}

function renderSnippet(content: string, query: string) {
  const needle = query.trim();
  if (!needle) return null;
  const idx = content.toLowerCase().indexOf(needle.toLowerCase());
  if (idx < 0) return null;
  const start = Math.max(0, idx - 24);
  const end = Math.min(content.length, idx + needle.length + 36);
  const before = (start > 0 ? "…" : "") + content.slice(start, idx);
  const match = content.slice(idx, idx + needle.length);
  const after = content.slice(idx + needle.length, end) + (end < content.length ? "…" : "");
  return (
    <span style={{ fontSize: "0.72rem", color: "var(--theme-text-secondary)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
      {before}
      <mark style={{ padding: "0 2px", borderRadius: 2 }}>{match}</mark>
      {after}
    </span>
  );
}

interface ChatThreadSearchProps {
  messages: readonly Message[];
  containerRef: RefObject<HTMLDivElement | null>;
}

export default function ChatThreadSearch({
  messages,
  containerRef,
}: ChatThreadSearchProps) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [pos, setPos] = useState(0);

  const matches = useMemo(
    () => findThreadMatches(messages, query),
    [messages, query],
  );
  const safePos = matches.length > 0 ? pos % matches.length : 0;
  const activeMessageIndex =
    matches.length > 0 ? matches[safePos] : null;

  const jump = (dir: 1 | -1) => {
    if (matches.length === 0) return;
    setPos((prev) => (prev + dir + matches.length) % matches.length);
  };

  const closeSearch = () => {
    setOpen(false);
    setQuery("");
    setPos(0);
  };

  useEffect(() => {
    if (!open || activeMessageIndex === null || messages.length === 0) return;
    const container = containerRef.current;
    if (!container) return;

    if (container.scrollHeight > 0) {
      container.scrollTop = Math.floor(
        (activeMessageIndex / messages.length) * container.scrollHeight,
      );
    }
    const targetSnippet = (messages[activeMessageIndex]?.content ?? "")
      .trim()
      .slice(0, 60)
      .toLowerCase();
    const scrollBubble = () => {
      const bubbles = container.querySelectorAll(".message-bubble");
      for (const bubble of bubbles) {
        const text = (bubble.textContent ?? "").toLowerCase();
        if (targetSnippet && text.includes(targetSnippet)) {
          bubble.scrollIntoView?.({ behavior: "smooth", block: "center" });
          return;
        }
      }
    };
    const raf =
      typeof requestAnimationFrame === "function"
        ? requestAnimationFrame(scrollBubble)
        : null;
    if (raf === null) scrollBubble();
    return () => {
      if (raf !== null && typeof cancelAnimationFrame === "function") {
        cancelAnimationFrame(raf);
      }
    };
  }, [open, activeMessageIndex, messages, containerRef]);

  const activeMessage =
    activeMessageIndex !== null ? messages[activeMessageIndex] : null;

  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        gap: 6,
        padding: "4px 12px",
        borderBottom: "1px solid var(--theme-border)",
        background: "var(--theme-input-bg)",
      }}
    >
      <div style={{ display: "flex", alignItems: "center", justifyContent: "flex-end", gap: 8 }}>
        <button
          type="button"
          onClick={() => (open ? closeSearch() : setOpen(true))}
          aria-expanded={open}
          aria-label={t("localChat.search.label", "Search thread")}
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: 5,
            background: "transparent",
            border: "1px solid rgba(255, 255, 255, 0.14)",
            color: "var(--theme-text-secondary)",
            borderRadius: 6,
            padding: "2px 8px",
            fontSize: "0.74rem",
            cursor: "pointer",
          }}
        >
          <Search size={13} aria-hidden="true" />
          <span>{t("localChat.search.label", "Search")}</span>
        </button>
      </div>

      {open && (
        <div
          role="search"
          style={{
            display: "flex",
            flexWrap: "wrap",
            alignItems: "center",
            gap: 6,
            paddingBottom: 4,
          }}
        >
          <input
            type="search"
            value={query}
            placeholder={t("localChat.search.placeholder", "Search messages…")}
            aria-label={t("localChat.search.placeholder", "Search messages…")}
            onChange={(e) => {
              setQuery(e.target.value);
              setPos(0);
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                if (e.nativeEvent.isComposing) return;
                jump(e.shiftKey ? -1 : 1);
              } else if (e.key === "Escape") {
                closeSearch();
              }
            }}
            style={{
              flex: "1 1 180px",
              minWidth: 140,
              background: "rgba(0, 0, 0, 0.18)",
              border: "1px solid rgba(255, 255, 255, 0.16)",
              borderRadius: 6,
              color: "var(--theme-text)",
              fontSize: "0.78rem",
              padding: "4px 8px",
            }}
          />
          {query.trim() && (
            <span
              role="status"
              style={{ fontSize: "0.74rem", color: "var(--theme-text-secondary)" }}
            >
              {matches.length === 0
                ? t("localChat.search.no_results", "No matches")
                : `${safePos + 1} / ${matches.length}`}
            </span>
          )}
          <button
            type="button"
            disabled={matches.length === 0}
            onClick={() => jump(-1)}
            aria-label={t("localChat.search.prev", "Previous match")}
            style={{
              background: "transparent",
              border: "1px solid rgba(255, 255, 255, 0.14)",
              color: "var(--theme-text)",
              borderRadius: 5,
              padding: "2px 6px",
              cursor: matches.length === 0 ? "default" : "pointer",
            }}
          >
            <ChevronUp size={14} />
          </button>
          <button
            type="button"
            disabled={matches.length === 0}
            onClick={() => jump(1)}
            aria-label={t("localChat.search.next", "Next match")}
            style={{
              background: "transparent",
              border: "1px solid rgba(255, 255, 255, 0.14)",
              color: "var(--theme-text)",
              borderRadius: 5,
              padding: "2px 6px",
              cursor: matches.length === 0 ? "default" : "pointer",
            }}
          >
            <ChevronDown size={14} />
          </button>
          <button
            type="button"
            onClick={closeSearch}
            aria-label={t("localChat.search.close", "Close search")}
            style={{
              background: "transparent",
              border: "1px solid rgba(255, 255, 255, 0.14)",
              color: "var(--theme-text-secondary)",
              borderRadius: 5,
              padding: "2px 6px",
              cursor: "pointer",
            }}
          >
            <X size={14} />
          </button>
          {activeMessage && renderSnippet(activeMessage.content, query)}
        </div>
      )}
    </div>
  );
}
