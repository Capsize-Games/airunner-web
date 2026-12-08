import { useTranslation } from "react-i18next";
import type { SyncConflictItem } from "../../hooks/syncPanelHelpers";
import styles from "./LocalChatWorkspace.module.css";

interface Props {
  conflicts: SyncConflictItem[];
  onResolve: (characterId: string, choice: "mine" | "theirs") => void;
}

export default function LocalSyncConflictList({ conflicts, onResolve }: Props) {
  const { t } = useTranslation();
  if (conflicts.length === 0) return null;
  return (
    <div className={styles.syncSection}>
      <strong className={styles.syncHeading}>
        {t("localChat.sync.conflict_title")}
      </strong>
      <ul className={styles.syncList}>
        {conflicts.map((c) => (
          <li key={c.id} className={styles.syncConflictRow}>
            <span>
              {c.mine.name} ({c.theirs.name})
            </span>
            <span className={styles.syncRowActions}>
              <button
                type="button"
                className={styles.ghostBtn}
                onClick={() => onResolve(c.id, "mine")}
              >
                {t("localChat.sync.keep_mine")}
              </button>
              <button
                type="button"
                className={styles.ghostBtn}
                onClick={() => onResolve(c.id, "theirs")}
              >
                {t("localChat.sync.keep_theirs")}
              </button>
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
