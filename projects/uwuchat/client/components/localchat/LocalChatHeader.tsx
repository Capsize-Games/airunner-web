import { Brain, KeyRound, Menu, Pencil, Settings2, Trash2 } from "lucide-react";
import { useTranslation } from "react-i18next";
import type { LocalCharacter } from "../../local_workspace/types";
import CharacterAvatar from "./CharacterAvatar";
import styles from "./LocalChatWorkspace.module.css";

interface Props {
  character: LocalCharacter;
  onOpenMobileSidebar: () => void;
  onEditCharacter: () => void;
  onClearThread: () => void;
  onOpenProvider: () => void;
  onOpenMemory: () => void;
  onOpenIdentity?: () => void;
}

export default function LocalChatHeader({
  character,
  onOpenMobileSidebar,
  onEditCharacter,
  onClearThread,
  onOpenProvider,
  onOpenMemory,
  onOpenIdentity,
}: Props) {
  const { t } = useTranslation();

  return (
    <header className={styles.chatHeader}>
      <div className={styles.headerLeft}>
        <button
          type="button"
          className={`${styles.ghostBtn} ${styles.mobileOnly}`}
          aria-label={t("localChat.header.open_menu")}
          onClick={onOpenMobileSidebar}
        >
          <Menu size={16} />
        </button>
        <CharacterAvatar character={character} />
        <div className={styles.headerMeta}>
          <div className={styles.headerTitle}>
            <span>{character.name}</span>
            <span className={styles.aiPill}>{t("localChat.header.ai_badge")}</span>
          </div>
          <div className={styles.headerSub}>{character.tagline}</div>
        </div>
      </div>

      <div className={styles.headerRight}>
        <button
          type="button"
          className={styles.ghostBtn}
          title={t("localChat.header.edit_title")}
          aria-label={t("localChat.header.edit_title")}
          onClick={onEditCharacter}
        >
          <Pencil size={13} />{" "}
          <span className={styles.btnText}>{t("localChat.header.edit_btn")}</span>
        </button>
        <button
          type="button"
          className={styles.ghostBtn}
          title={t("localChat.header.clear_title")}
          aria-label={t("localChat.header.clear_title")}
          onClick={onClearThread}
        >
          <Trash2 size={13} />{" "}
          <span className={styles.btnText}>{t("localChat.header.clear_btn")}</span>
        </button>
        <button
          type="button"
          className={styles.ghostBtn}
          title={t("localChat.header.memory_title")}
          aria-label={t("localChat.header.memory_title")}
          onClick={onOpenMemory}
        >
          <Brain size={13} />{" "}
          <span className={styles.btnText}>{t("localChat.header.memory_btn")}</span>
        </button>
        <button
          type="button"
          className={styles.ghostBtn}
          title={t("localChat.header.model_title")}
          aria-label={t("localChat.header.model_title")}
          onClick={onOpenProvider}
        >
          <Settings2 size={13} />{" "}
          <span className={styles.btnText}>{t("localChat.header.model_btn")}</span>
        </button>
        {onOpenIdentity && (
          <button
            type="button"
            className={styles.ghostBtn}
            title={t("localChat.identity.title")}
            aria-label={t("localChat.identity.btn")}
            onClick={onOpenIdentity}
          >
            <KeyRound size={13} />{" "}
            <span className={styles.btnText}>{t("localChat.identity.btn")}</span>
          </button>
        )}
      </div>
    </header>
  );
}
