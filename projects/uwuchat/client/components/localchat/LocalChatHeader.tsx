import { Menu, Pencil, Settings2, Trash2 } from "lucide-react";
import type { LocalCharacter } from "../../local_workspace/types";
import styles from "./LocalChatWorkspace.module.css";

interface Props {
  character: LocalCharacter;
  onOpenMobileSidebar: () => void;
  onEditCharacter: () => void;
  onClearThread: () => void;
  onOpenProvider: () => void;
}

export default function LocalChatHeader({
  character,
  onOpenMobileSidebar,
  onEditCharacter,
  onClearThread,
  onOpenProvider,
}: Props) {
  return (
    <header className={styles.chatHeader}>
      <div className={styles.headerLeft}>
        <button
          type="button"
          className={`${styles.ghostBtn} ${styles.mobileOnly}`}
          aria-label="Open characters menu"
          onClick={onOpenMobileSidebar}
        >
          <Menu size={16} />
        </button>
        <div
          className={styles.avatar}
          style={{ background: character.accent }}
          aria-hidden="true"
        >
          {character.name.slice(0, 1).toUpperCase()}
        </div>
        <div style={{ minWidth: 0 }}>
          <div className={styles.headerTitle}>
            <span>{character.name}</span>
            <span className={styles.aiPill}>AI</span>
          </div>
          <div className={styles.headerSub}>{character.tagline}</div>
        </div>
      </div>

      <div className={styles.headerRight}>
        <button
          type="button"
          className={styles.ghostBtn}
          title="Edit character"
          aria-label="Edit character"
          onClick={onEditCharacter}
        >
          <Pencil size={13} /> <span className={styles.btnText}>Edit</span>
        </button>
        <button
          type="button"
          className={styles.ghostBtn}
          title="Reset conversation"
          aria-label="Clear conversation"
          onClick={onClearThread}
        >
          <Trash2 size={13} /> <span className={styles.btnText}>Clear</span>
        </button>
        <button
          type="button"
          className={styles.ghostBtn}
          title="Model & provider setup"
          aria-label="Model setup"
          onClick={onOpenProvider}
        >
          <Settings2 size={13} /> <span className={styles.btnText}>Model</span>
        </button>
      </div>
    </header>
  );
}
