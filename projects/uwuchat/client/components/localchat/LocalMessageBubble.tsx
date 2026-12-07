import ReactMarkdown from "react-markdown";
import rehypeKatex from "rehype-katex";
import rehypeSanitize from "rehype-sanitize";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import type { LocalCharacter, LocalMessage } from "../../local_workspace/types";
import styles from "./LocalChatWorkspace.module.css";

interface Props {
  message: LocalMessage;
  character: LocalCharacter;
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
            remarkPlugins={[remarkGfm, remarkMath]}
            rehypePlugins={[rehypeSanitize, rehypeKatex]}
          >
            {message.content || "…"}
          </ReactMarkdown>
        )}
      </div>
    </div>
  );
}
