import { useState } from "react";
import type { ComponentPropsWithoutRef } from "react";
import { useTranslation } from "react-i18next";
import ReactMarkdown from "react-markdown";
import rehypeKatex from "rehype-katex";
import rehypeSanitize, { defaultSchema } from "rehype-sanitize";
import remarkMath from "remark-math";
import { formatMessageTime } from "../../local_workspace/timeDividers";
import type { LocalCharacter, LocalMessage } from "../../local_workspace/types";
import { GFM_PLUGINS } from "../../utils/markdownPlugins";
import styles from "./LocalChatWorkspace.module.css";

interface Props {
  message: LocalMessage;
  character: LocalCharacter;
  locale?: string;
  attachmentUrls?: Record<string, string>;
  onSpeak?: (text: string) => void;
  speaking?: boolean;
}

const MATH_SCHEMA = {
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

function SafeLink({ href, children, ...rest }: ComponentPropsWithoutRef<"a">) {
  if (!href || !SAFE_LINK_RE.test(href.trim())) return <span>{children}</span>;
  return (
    <a {...rest} href={href} target="_blank" rel="noopener noreferrer">
      {children}
    </a>
  );
}

function CopyButton({ text }: { text: string }) {
  const { t } = useTranslation();
  const [done, setDone] = useState(false);
  return (
    <button
      type="button"
      className={styles.ghostBtn}
      aria-label={t("localChat.ux.copy_code")}
      onClick={() => {
        void navigator.clipboard?.writeText(text).then(() => {
          setDone(true);
          setTimeout(() => setDone(false), 1200);
        });
      }}
    >
      {done ? t("localChat.ux.copied") : t("localChat.ux.copy_code")}
    </button>
  );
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
  const isUser = props.message.role === "user";
  const rowClass = `${styles.msgRow} ${
    isUser ? styles.msgRowUser : styles.msgRowBot
  }`;
  const bubbleClass = `${styles.bubble} ${
    props.message.error
      ? styles.bubbleError
      : isUser
        ? styles.bubbleUser
        : styles.bubbleBot
  }`;
  const parts = props.message.parts ?? [];
  const images = parts.filter((p) => p.kind === "image");
  const time = formatMessageTime(
    props.message.createdAt,
    props.locale ?? i18n.language,
  );

  return (
    <div className={rowClass}>
      {!isUser && (
        <div
          className={styles.avatar}
          style={{ background: props.character.accent }}
          aria-hidden="true"
        >
          {(props.character.name ?? "?").slice(0, 1).toUpperCase()}
        </div>
      )}
      <div className={bubbleClass} role={props.message.error ? "alert" : undefined}>
        {!isUser && <Reasoning text={props.message.reasoning ?? ""} />}
        {isUser ? (
          <div style={{ whiteSpace: "pre-wrap" }}>{props.message.content}</div>
        ) : (
          <ReactMarkdown
            remarkPlugins={[...GFM_PLUGINS, remarkMath]}
            rehypePlugins={[[rehypeSanitize, MATH_SCHEMA], rehypeKatex]}
            components={{
              a: SafeLink,
              pre: ({ children }) => (
                <div>
                  <pre>{children}</pre>
                  <CopyButton text={props.message.content} />
                </div>
              ),
            }}
          >
            {props.message.content || "…"}
          </ReactMarkdown>
        )}
        {images.map((p) =>
          p.kind === "image" && props.attachmentUrls?.[p.blobId] ? (
            <img
              key={p.blobId}
              src={props.attachmentUrls[p.blobId]}
              alt={p.name ?? t("localChat.attach.image_alt")}
              className={styles.attachedImage}
            />
          ) : null,
        )}
        <div className={styles.msgMeta}>
          {time && <time className={styles.msgTime}>{time}</time>}
          {!isUser && !props.message.error && props.onSpeak && (
            <button
              type="button"
              className={styles.ghostBtn}
              onClick={() => props.onSpeak?.(props.message.content)}
            >
              {props.speaking
                ? t("localChat.voice.stop_btn")
                : t("localChat.voice.play_btn")}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
