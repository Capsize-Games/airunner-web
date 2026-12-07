import { useRef } from "react";
import {
  Download,
  HardDrive,
  Plus,
  SlidersHorizontal,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import type {
  LocalCharacter,
  LocalMessage,
  LocalProviderConfig,
} from "../../local_workspace/types";
import { stripMarkdownPreview } from "../../utils/stripMarkdownPreview";
import styles from "./LocalChatWorkspace.module.css";

interface Props {
  open: boolean;
  onCloseMobile: () => void;
  characters: LocalCharacter[];
  threads: Record<string, LocalMessage[]>;
  activeId: string;
  provider: LocalProviderConfig;
  providerReady: boolean;
  onSelect: (id: string) => void;
  onNewCharacter: () => void;
  onOpenProvider: () => void;
  onExport: () => void;
  onImportText: (raw: string) => void;
  onWipe: () => void;
}

function providerLabel(kind: LocalProviderConfig["kind"]): string {
  if (kind === "airunner") return "AI Runner Local";
  if (kind === "ollama") return "Ollama Local";
  return "OpenRouter BYOK";
}

export default function LocalSidebar(props: Props) {
  const fileRef = useRef<HTMLInputElement>(null);

  const handleFile = (file: File | undefined) => {
    if (!file) return;
    file.text().then(props.onImportText).catch(() => {});
  };

  return (
    <aside
      className={`${styles.sidebar} ${props.open ? styles.sidebarOpen : ""}`}
      aria-label="Characters and local storage controls"
    >
      <div className={styles.sideHead}>
        <a href="/" className={styles.brand}>
          <img
            src="/uwuchat-icon.svg"
            alt=""
            width={24}
            height={24}
            style={{ borderRadius: 7 }}
          />
          <span>UwUChat</span>
        </a>
        <button
          type="button"
          className={`${styles.ghostBtn} ${styles.mobileOnly}`}
          aria-label="Close sidebar"
          onClick={props.onCloseMobile}
        >
          <X size={15} />
        </button>
      </div>

      <button
        type="button"
        className={styles.providerCard}
        onClick={props.onOpenProvider}
      >
        <span className={styles.providerMeta}>
          <span className={styles.providerLabel}>
            {providerLabel(props.provider.kind)}
          </span>
          <span className={styles.providerValue}>
            {props.providerReady
              ? props.provider.model || "Ready"
              : "Click to connect model"}
          </span>
        </span>
        <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
          <span
            className={`${styles.dot} ${
              props.providerReady ? styles.dotReady : styles.dotWarn
            }`}
          />
          <SlidersHorizontal size={14} />
        </span>
      </button>

      <button
        type="button"
        className={styles.newCharBtn}
        onClick={props.onNewCharacter}
      >
        <Plus size={15} /> New Character
      </button>

      <div className={styles.roster}>
        {props.characters.map((char) => {
          const list = props.threads[char.id] ?? [];
          const rawLast = list[list.length - 1]?.content ?? char.tagline;
          const last = stripMarkdownPreview(rawLast);
          const active = char.id === props.activeId;
          return (
            <button
              key={char.id}
              type="button"
              className={`${styles.rosterItem} ${
                active ? styles.rosterItemActive : ""
              }`}
              onClick={() => {
                props.onSelect(char.id);
                props.onCloseMobile();
              }}
            >
              <span
                className={styles.avatar}
                style={{ background: char.accent }}
                aria-hidden="true"
              >
                {char.name.slice(0, 1).toUpperCase()}
              </span>
              <span className={styles.rosterText}>
                <span className={styles.rosterName}>{char.name}</span>
                <span className={styles.rosterPreview}>{last}</span>
              </span>
            </button>
          );
        })}
      </div>

      <div className={styles.sideFooter}>
        <div className={styles.sideBadge}>
          <HardDrive size={12} /> Stored locally in your browser only
        </div>
        <div className={styles.sideActions}>
          <button
            type="button"
            className={styles.ghostBtn}
            onClick={props.onExport}
          >
            <Download size={12} /> Export
          </button>
          <button
            type="button"
            className={styles.ghostBtn}
            onClick={() => fileRef.current?.click()}
          >
            <Upload size={12} /> Import
          </button>
          <input
            ref={fileRef}
            type="file"
            accept="application/json"
            style={{ display: "none" }}
            onChange={(e) => handleFile(e.target.files?.[0])}
          />
          <button
            type="button"
            className={`${styles.ghostBtn} ${styles.dangerBtn}`}
            onClick={props.onWipe}
          >
            <Trash2 size={12} /> Wipe
          </button>
        </div>
      </div>
    </aside>
  );
}
