import { useState } from "react";
import { Check, Copy, Pencil, RefreshCcw, RotateCcw, Trash2 } from "lucide-react";
import { useTranslation } from "react-i18next";
import { formatMessageTime } from "../../local_workspace/timeDividers";
import { messageText } from "../../local_workspace/types";
import type { LocalCharacter, LocalMessage } from "../../local_workspace/types";
import type { VoiceBackendKind } from "../../local_workspace/voice";
import CharacterAvatar from "./CharacterAvatar";
import styles from "./LocalChatWorkspace.module.css";
import LocalMessageMarkdown, { highlightPlainText } from "./LocalMessageMarkdown";
import LocalMessageParts from "./LocalMessageParts";

interface Props {
  message: LocalMessage;
  character: LocalCharacter;
  highlightQuery: string;
  copied: boolean;
  onCopy: (id: string) => void;
  onSaveEdit: (id: string, text: string) => void;
  onDelete: (id: string) => void;
  onRetry: (id: string) => void;
  onRegenerate: (id: string) => void;
  locale?: string;
  attachmentUrls?: Record<string, string>;
  onSpeak?: (text: string) => void;
  onStopSpeech?: () => void;
  speaking?: boolean;
  voiceBackend?: VoiceBackendKind | null;
}

function Reasoning({ text }: { text: string }) {
  const { t } = useTranslation();
  if (!text.trim()) return null;
  return (
    <details className={styles.reasoning}>
      <summary>{t("localChat.ux.show_thinking")}</summary>
      <div className={styles.reasoningBody}>{text}</div>
    </details>
  );
}

export default function LocalMessageBubble(props: Props) {
  const { t, i18n } = useTranslation();
  const { message } = props;
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const isUser = message.role === "user";
  const rowClass = `${styles.msgRow} ${isUser ? styles.msgRowUser : styles.msgRowBot}`;
  const bubbleClass = `${styles.bubble} ${
    message.error ? styles.bubbleError : isUser ? styles.bubbleUser : styles.bubbleBot
  }`;
  const body = messageText(message);
  const time = formatMessageTime(message.createdAt, props.locale ?? i18n.language);

  return (
    <div className={rowClass} id={`msg-${message.id}`}>
      {!isUser && <CharacterAvatar character={props.character} />}
      <div style={{ minWidth: 0 }}>
        <div className={bubbleClass} role={message.error ? "alert" : undefined}>
          {!isUser && <Reasoning text={message.reasoning ?? ""} />}
          {editing ? (
            <div>
              <textarea
                className={styles.input}
                rows={3}
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                aria-label={t("localChat.message.edit")}
              />
              <div className={styles.msgActions}>
                <button
                  type="button"
                  className={styles.ghostBtn}
                  onClick={() => {
                    setEditing(false);
                    props.onSaveEdit(message.id, draft);
                  }}
                >
                  <Check size={13} /> {t("localChat.message.save")}
                </button>
                <button
                  type="button"
                  className={styles.ghostBtn}
                  onClick={() => setEditing(false)}
                >
                  {t("localChat.message.cancel")}
                </button>
              </div>
            </div>
          ) : isUser ? (
            body ? <span>{highlightPlainText(body, props.highlightQuery)}</span> : null
          ) : (
            <LocalMessageMarkdown body={body} highlightQuery={props.highlightQuery} />
          )}
          <LocalMessageParts parts={message.parts} attachmentUrls={props.attachmentUrls} />
          <div className={styles.msgMeta}>
            {time && <time className={styles.msgTime}>{time}</time>}
            {!isUser && !message.error && props.onSpeak && (
              <>
                <button
                  type="button"
                  className={styles.ghostBtn}
                  onClick={() =>
                    props.speaking ? props.onStopSpeech?.() : props.onSpeak?.(body)
                  }
                >
                  {props.speaking
                    ? t("localChat.voice.stop_btn")
                    : t("localChat.voice.play_btn")}
                </button>
                {props.voiceBackend === "browser" && (
                  <span className={styles.voiceBadge}>
                    {t("localChat.voice.browser_label")}
                  </span>
                )}
              </>
            )}
          </div>
        </div>
        {!editing && (
          <div className={styles.msgActions}>
            <button
              type="button"
              className={styles.ghostBtn}
              title={t("localChat.message.copy")}
              onClick={() => props.onCopy(message.id)}
            >
              {props.copied ? <Check size={13} /> : <Copy size={13} />}{" "}
              {props.copied ? t("localChat.message.copied") : t("localChat.message.copy")}
            </button>
            <button
              type="button"
              className={styles.ghostBtn}
              title={t("localChat.message.edit")}
              onClick={() => {
                setDraft(body);
                setEditing(true);
              }}
            >
              <Pencil size={13} /> {t("localChat.message.edit")}
            </button>
            <button
              type="button"
              className={styles.ghostBtn}
              title={t("localChat.message.delete")}
              onClick={() => props.onDelete(message.id)}
            >
              <Trash2 size={13} /> {t("localChat.message.delete")}
            </button>
            {message.error && (
              <button
                type="button"
                className={styles.ghostBtn}
                title={t("localChat.message.retry")}
                onClick={() => props.onRetry(message.id)}
              >
                <RotateCcw size={13} /> {t("localChat.message.retry")}
              </button>
            )}
            {!isUser && !message.error && (
              <button
                type="button"
                className={styles.ghostBtn}
                title={t("localChat.message.regenerate")}
                onClick={() => props.onRegenerate(message.id)}
              >
                <RefreshCcw size={13} /> {t("localChat.message.regenerate")}
              </button>
            )}
            {message.editedAt && (
              <span className={styles.editedMark}>{t("localChat.message.edited")}</span>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
