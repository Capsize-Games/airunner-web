import type { ComponentPropsWithoutRef, ReactNode } from "react";
import { useState } from "react";
import {
  Check,
  Copy,
  Pencil,
  RefreshCcw,
  RotateCcw,
  Trash2,
} from "lucide-react";
import { useTranslation } from "react-i18next";
import ReactMarkdown from "react-markdown";
import rehypeKatex from "rehype-katex";
import rehypeSanitize, { defaultSchema } from "rehype-sanitize";
import remarkMath from "remark-math";
import { messageText } from "../../local_workspace/types";
import type { LocalCharacter, LocalMessage } from "../../local_workspace/types";
import styles from "./LocalChatWorkspace.module.css";
import { GFM_PLUGINS } from "../../utils/markdownPlugins";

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
}

const MATH_SANITIZE_SCHEMA = {
  ...defaultSchema,
  attributes: {
    ...defaultSchema.attributes,
    code: [
      ...(defaultSchema.attributes?.code ?? []),
      ["className", "language-math", "math-inline", "math-display"],
    ],
  },
};

const SAFE_LINK_RE = /^(https?:\/\/|mailto:)/i;

function SafeExternalLink({
  href,
  children,
  ...rest
}: ComponentPropsWithoutRef<"a">) {
  if (!href || !SAFE_LINK_RE.test(href.trim())) {
    return <span>{children}</span>;
  }
  return (
    <a {...rest} href={href} target="_blank" rel="noopener noreferrer">
      {children}
    </a>
  );
}

function highlightPlainText(text: string, query: string): ReactNode {
  const needle = query.trim().slice(0, 200).toLowerCase();
  if (!needle) return text;
  const lower = text.toLowerCase();
  const out: ReactNode[] = [];
  let i = 0;
  let k = 0;
  while (out.length < 400) {
    const at = lower.indexOf(needle, i);
    if (at === -1) break;
    if (at > i) out.push(text.slice(i, at));
    out.push(<mark key={k}>{text.slice(at, at + needle.length)}</mark>);
    k += 1;
    i = at + needle.length;
  }
  out.push(text.slice(i));
  return out;
}

export default function LocalMessageBubble(props: Props) {
  const { t } = useTranslation();
  const { message } = props;
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const isUser = message.role === "user";
  const rowClass = `${styles.msgRow} ${
    isUser ? styles.msgRowUser : styles.msgRowBot
  }`;
  const bubbleClass = `${styles.bubble} ${
    message.error
      ? styles.bubbleError
      : isUser
        ? styles.bubbleUser
        : styles.bubbleBot
  }`;

  const beginEdit = () => {
    setDraft(messageText(message));
    setEditing(true);
  };

  const commitEdit = () => {
    setEditing(false);
    props.onSaveEdit(message.id, draft);
  };

  const body = messageText(message);
  return (
    <div className={rowClass} id={`msg-${message.id}`}>
      {!isUser && (
        <div
          className={styles.avatar}
          style={{ background: props.character.accent }}
          aria-hidden="true"
        >
          {props.character.name.slice(0, 1).toUpperCase()}
        </div>
      )}
      <div style={{ minWidth: 0 }}>
        <div className={bubbleClass} role={message.error ? "alert" : undefined}>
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
                  onClick={commitEdit}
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
            highlightPlainText(body, props.highlightQuery)
          ) : (
            <ReactMarkdown
              remarkPlugins={[...GFM_PLUGINS, remarkMath]}
              rehypePlugins={[[rehypeSanitize, MATH_SANITIZE_SCHEMA], rehypeKatex]}
              components={{ a: SafeExternalLink }}
            >
              {body || "…"}
            </ReactMarkdown>
          )}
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
              {props.copied
                ? t("localChat.message.copied")
                : t("localChat.message.copy")}
            </button>
            <button
              type="button"
              className={styles.ghostBtn}
              title={t("localChat.message.edit")}
              onClick={beginEdit}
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
              <span className={styles.editedMark}>
                {t("localChat.message.edited")}
              </span>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
