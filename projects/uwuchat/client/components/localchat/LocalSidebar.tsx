import { useEffect, useRef, useState } from "react";
import {
  Download,
  HardDrive,
  Plus,
  SlidersHorizontal,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { visibleMessages } from "../../local_workspace/messageOps";
import type {
  LocalCharacter,
  LocalMessage,
  LocalProviderConfig,
} from "../../local_workspace/types";
import { messageText } from "../../local_workspace/types";
import { estimateAttachmentsBytes } from "../../local_workspace/workspaceStore";
import { stripMarkdownPreview } from "../../utils/stripMarkdownPreview";
import { LanguageSwitcher } from "../layout/LanguageSwitcher";
import CharacterAvatar from "./CharacterAvatar";
import styles from "./LocalChatWorkspace.module.css";

interface Props {
  open: boolean;
  onCloseMobile: () => void;
  characters: LocalCharacter[];
  threads: Record<string, LocalMessage[]>;
  branches?: Record<string, string | null>;
  activeId: string;
  provider: LocalProviderConfig;
  providerReady: boolean;
  onSelect: (id: string) => void;
  onNewCharacter: () => void;
  onOpenProvider: () => void;
  onExport: (includeImages: boolean) => void;
  onImportText: (raw: string) => void;
  onImportError?: (msg: string) => void;
  onWipe: () => void;
}

export default function LocalSidebar(props: Props) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const fileRef = useRef<HTMLInputElement>(null);
  const [includeImages, setIncludeImages] = useState(false);
  const [attachBytes, setAttachBytes] = useState(0);

  useEffect(() => {
    if (!includeImages) return;
    let active = true;
    void estimateAttachmentsBytes().then((bytes) => {
      if (active) setAttachBytes(bytes);
    });
    return () => {
      active = false;
    };
  }, [includeImages]);

  const providerLabel = (kind: LocalProviderConfig["kind"]): string => {
    if (kind === "airunner") return t("localChat.sidebar.provider_airunner");
    if (kind === "ollama") return t("localChat.sidebar.provider_ollama");
    return t("localChat.sidebar.provider_openrouter");
  };

  const handleFile = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    file
      .text()
      .then(props.onImportText)
      .catch(() => {
        props.onImportError?.(t("localChat.banners.import_error"));
      });
  };

  const sizeLabel =
    attachBytes >= 1024 * 1024
      ? ` (~${(attachBytes / (1024 * 1024)).toFixed(1)} MB)`
      : attachBytes > 0
        ? ` (~${Math.max(1, Math.round(attachBytes / 1024))} KB)`
        : "";

  return (
    <aside
      className={`${styles.sidebar} ${props.open ? styles.sidebarOpen : ""}`}
      aria-label="Characters and local storage controls"
    >
      <div className={styles.sideHead}>
        <a
          href="/"
          className={styles.brand}
          onClick={(e) => {
            e.preventDefault();
            navigate("/");
          }}
        >
          <img
            src="/uwuchat-icon.svg"
            alt=""
            width={24}
            height={24}
            style={{ borderRadius: 7 }}
          />
          <span>UwUChat</span>
        </a>
        <div style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
          <LanguageSwitcher />
          <button
            type="button"
            className={`${styles.ghostBtn} ${styles.mobileOnly}`}
            aria-label={t("localChat.sidebar.close_sidebar")}
            onClick={props.onCloseMobile}
          >
            <X size={15} />
          </button>
        </div>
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
              ? props.provider.model || t("localChat.sidebar.ready")
              : t("localChat.sidebar.click_connect")}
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
        <Plus size={15} /> {t("localChat.sidebar.new_character")}
      </button>

      <div className={styles.roster}>
        {props.characters.map((char) => {
          const list = visibleMessages(
            props.threads[char.id] ?? [],
            props.branches?.[char.id] ?? null,
          );
          const lastMsg = list[list.length - 1];
          const rawLast = lastMsg ? messageText(lastMsg) : char.tagline;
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
              <CharacterAvatar character={char} />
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
          <HardDrive size={12} /> {t("localChat.sidebar.local_only_badge")}
        </div>
        <label className={styles.exportCheck}>
          <input
            type="checkbox"
            checked={includeImages}
            onChange={(e) => setIncludeImages(e.target.checked)}
          />
          <span>{t("localChat.export.include_images_label")}</span>
        </label>
        {includeImages && (
          <div className={styles.exportWarn}>
            {t("localChat.export.images_size_warn")}
            {sizeLabel}
          </div>
        )}
        <div className={styles.sideActions}>
          <button
            type="button"
            className={styles.ghostBtn}
            onClick={() => props.onExport(includeImages)}
          >
            <Download size={12} /> {t("localChat.sidebar.export_btn")}
          </button>
          <button
            type="button"
            className={styles.ghostBtn}
            onClick={() => fileRef.current?.click()}
          >
            <Upload size={12} /> {t("localChat.sidebar.import_btn")}
          </button>
          <input
            ref={fileRef}
            type="file"
            accept="application/json"
            style={{ display: "none" }}
            onChange={handleFile}
          />
          <button
            type="button"
            className={`${styles.ghostBtn} ${styles.dangerBtn}`}
            onClick={props.onWipe}
          >
            <Trash2 size={12} /> {t("localChat.sidebar.wipe_btn")}
          </button>
        </div>
      </div>
    </aside>
  );
}
