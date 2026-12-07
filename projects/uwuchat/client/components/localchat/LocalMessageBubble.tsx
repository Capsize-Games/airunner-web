import type { ComponentPropsWithoutRef } from "react";
import ReactMarkdown from "react-markdown";
import rehypeKatex from "rehype-katex";
import rehypeSanitize, { defaultSchema } from "rehype-sanitize";
import remarkMath from "remark-math";
import type { LocalCharacter, LocalMessage } from "../../local_workspace/types";
import styles from "./LocalChatWorkspace.module.css";
import { GFM_PLUGINS } from "../../utils/markdownPlugins";

interface Props {
  message: LocalMessage;
  character: LocalCharacter;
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

export default function LocalMessageBubble({ message, character }: Props) {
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

  return (
    <div className={rowClass}>
      {!isUser && (
        <div
          className={styles.avatar}
          style={{ background: character.accent }}
          aria-hidden="true"
        >
          {character.name.slice(0, 1).toUpperCase()}
        </div>
      )}
      <div className={bubbleClass} role={message.error ? "alert" : undefined}>
        {isUser ? (
          message.content
        ) : (
          <ReactMarkdown
            remarkPlugins={[...GFM_PLUGINS, remarkMath]}
            rehypePlugins={[[rehypeSanitize, MATH_SANITIZE_SCHEMA], rehypeKatex]}
            components={{ a: SafeExternalLink }}
          >
            {message.content || "…"}
          </ReactMarkdown>
        )}
      </div>
    </div>
  );
}
