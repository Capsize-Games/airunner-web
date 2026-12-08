import { useTranslation } from "react-i18next";
import { suggestSlashCommands } from "../../local_workspace/tools";
import styles from "./LocalChatWorkspace.module.css";

interface Props {
  draft: string;
  onPick: (prefix: string) => void;
}

export default function SlashSuggest({ draft, onPick }: Props) {
  const { t } = useTranslation();
  if (!draft.startsWith("/") || draft.includes(" ")) return null;
  const matches = suggestSlashCommands(draft);
  if (!matches.length) {
    return (
      <div className={styles.slashMenu}>
        <div className={styles.slashEmpty} role="status" aria-live="polite">
          {t("localChat.commands.unknown_hint")}
        </div>
      </div>
    );
  }
  return (
    <div className={styles.slashMenu}>
      <ul
        className={styles.slashList}
        role="listbox"
        aria-label={t("localChat.commands.list_label")}
      >
        {matches.map((d) => (
          <li key={d.name} className={styles.slashItem} role="option" aria-selected={false}>
            <button
              type="button"
              className={styles.slashBtn}
              onClick={() => onPick(`/${d.name} `)}
            >
              {d.hint}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
