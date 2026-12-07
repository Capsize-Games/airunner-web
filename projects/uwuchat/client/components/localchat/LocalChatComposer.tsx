import { RotateCcw, Send, Square } from "lucide-react";
import { useTranslation } from "react-i18next";
import styles from "./LocalChatWorkspace.module.css";

interface Props {
  characterName: string;
  modelLabel: string;
  draft: string;
  setDraft: (v: string) => void;
  streaming: boolean;
  onSend: () => void;
  onStop: () => void;
  onRetry: () => void;
  onOpenProvider: () => void;
}

export default function LocalChatComposer(props: Props) {
  const { t } = useTranslation();

  return (
    <div className={styles.composerWrap}>
      <div className={styles.composerBox}>
        <textarea
          className={styles.textarea}
          rows={2}
          value={props.draft}
          placeholder={t("localChat.composer.placeholder", {
            name: props.characterName,
          })}
          onChange={(e) => props.setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              props.onSend();
            }
          }}
        />
        <div className={styles.composerFoot}>
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <button
              type="button"
              className={styles.ghostBtn}
              onClick={props.onOpenProvider}
            >
              {props.modelLabel || t("localChat.composer.choose_model")}
            </button>
            <button
              type="button"
              className={styles.ghostBtn}
              disabled={props.streaming}
              onClick={props.onRetry}
              title={t("localChat.composer.retry_title")}
            >
              <RotateCcw size={13} /> {t("localChat.composer.retry_btn")}
            </button>
          </div>
          {props.streaming ? (
            <button
              type="button"
              className={`${styles.sendBtn} ${styles.stopBtn}`}
              onClick={props.onStop}
            >
              <Square size={13} /> {t("localChat.composer.stop_btn")}
            </button>
          ) : (
            <button
              type="button"
              className={styles.sendBtn}
              disabled={!props.draft.trim()}
              onClick={props.onSend}
            >
              <Send size={13} /> {t("localChat.composer.send_btn")}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
