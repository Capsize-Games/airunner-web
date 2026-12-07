import { RotateCcw, Send, Square } from "lucide-react";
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
  return (
    <div className={styles.composerWrap}>
      <div className={styles.composerBox}>
        <textarea
          className={styles.textarea}
          rows={2}
          value={props.draft}
          placeholder={`Message ${props.characterName} (AI)…`}
          onChange={(e) => props.setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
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
              {props.modelLabel || "Choose model"}
            </button>
            <button
              type="button"
              className={styles.ghostBtn}
              disabled={props.streaming}
              onClick={props.onRetry}
              title="Regenerate last reply"
            >
              <RotateCcw size={13} /> Retry
            </button>
          </div>
          {props.streaming ? (
            <button
              type="button"
              className={`${styles.sendBtn} ${styles.stopBtn}`}
              onClick={props.onStop}
            >
              <Square size={13} /> Stop
            </button>
          ) : (
            <button
              type="button"
              className={styles.sendBtn}
              disabled={!props.draft.trim()}
              onClick={props.onSend}
            >
              <Send size={13} /> Send
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
