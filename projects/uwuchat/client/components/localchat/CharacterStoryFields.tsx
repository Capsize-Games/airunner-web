import { useTranslation } from "react-i18next";
import type { ExampleDialogue } from "../../local_workspace/types";
import styles from "./LocalChatWorkspace.module.css";

interface Props {
  dialogues: ExampleDialogue[];
  onDialogues: (next: ExampleDialogue[]) => void;
  lore: string[];
  onLore: (next: string[]) => void;
}

export default function CharacterStoryFields(props: Props) {
  const { t } = useTranslation();
  const { dialogues, onDialogues, lore, onLore } = props;

  return (
    <>
      <div className={styles.field}>
        <span>{t("localChat.character.dialogue_label")}</span>
        <small style={{ opacity: 0.75 }}>
          {t("localChat.character.dialogue_hint")}
        </small>
        {dialogues.map((pair, idx) => (
          <div key={idx} style={{ display: "grid", gap: 6 }}>
            <input
              className={styles.input}
              value={pair.user}
              placeholder={t("localChat.character.dialogue_user_ph")}
              onChange={(e) => {
                const next = [...dialogues];
                next[idx] = { ...next[idx], user: e.target.value };
                onDialogues(next);
              }}
            />
            <div style={{ display: "flex", gap: 6 }}>
              <input
                className={styles.input}
                value={pair.assistant}
                placeholder={t("localChat.character.dialogue_asst_ph")}
                onChange={(e) => {
                  const next = [...dialogues];
                  next[idx] = { ...next[idx], assistant: e.target.value };
                  onDialogues(next);
                }}
              />
              <button
                type="button"
                className={`${styles.ghostBtn} ${styles.dangerBtn}`}
                aria-label={t("localChat.character.dialogue_remove")}
                onClick={() => onDialogues(dialogues.filter((_, i) => i !== idx))}
              >
                ×
              </button>
            </div>
          </div>
        ))}
        {dialogues.length < 20 && (
          <div>
            <button
              type="button"
              className={styles.ghostBtn}
              onClick={() => onDialogues([...dialogues, { user: "", assistant: "" }])}
            >
              {t("localChat.character.dialogue_add")}
            </button>
          </div>
        )}
      </div>

      <div className={styles.field}>
        <span>{t("localChat.character.lore_label")}</span>
        <small style={{ opacity: 0.75 }}>
          {t("localChat.character.lore_hint")}
        </small>
        {lore.map((line, idx) => (
          <div key={idx} style={{ display: "flex", gap: 6 }}>
            <input
              className={styles.input}
              value={line}
              placeholder={t("localChat.character.lore_placeholder")}
              onChange={(e) => {
                const next = [...lore];
                next[idx] = e.target.value;
                onLore(next);
              }}
            />
            <button
              type="button"
              className={`${styles.ghostBtn} ${styles.dangerBtn}`}
              aria-label={t("localChat.character.lore_remove")}
              onClick={() => onLore(lore.filter((_, i) => i !== idx))}
            >
              ×
            </button>
          </div>
        ))}
        {lore.length < 50 && (
          <div>
            <button
              type="button"
              className={styles.ghostBtn}
              onClick={() => onLore([...lore, ""])}
            >
              {t("localChat.character.lore_add")}
            </button>
          </div>
        )}
      </div>
    </>
  );
}
