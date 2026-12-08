import type { RefObject } from "react";
import { useTranslation } from "react-i18next";
import {
  formatGapLabel,
  isTimeGap,
} from "../../local_workspace/timeDividers";
import type {
  LocalCharacter,
  LocalMessage,
} from "../../local_workspace/types";
import styles from "./LocalChatWorkspace.module.css";
import LocalMessageBubble from "./LocalMessageBubble";

interface Props {
  messages: LocalMessage[];
  character: LocalCharacter;
  highlightQuery: string;
  copiedId: string;
  onCopy: (id: string) => void;
  onSaveEdit: (id: string, text: string) => void;
  onDelete: (id: string) => void;
  onRetry: (id: string) => void;
  onRegenerate: (id: string) => void;
  endRef: RefObject<HTMLDivElement | null>;
  locale?: string;
  attachmentUrls?: Record<string, string>;
  onSpeak?: (text: string) => void;
  speaking?: boolean;
}

export default function LocalThreadView(props: Props) {
  const { i18n } = useTranslation();
  const locale = props.locale ?? i18n.language;
  return (
    <section className={styles.messages} aria-label="Conversation">
      {props.messages.map((msg, idx) => {
        const prev = props.messages[idx - 1];
        const gap = prev && isTimeGap(prev.createdAt, msg.createdAt);
        return (
          <div key={msg.id}>
            {gap && (
              <div className={styles.gapDivider}>
                {formatGapLabel(msg.createdAt, locale)}
              </div>
            )}
            <LocalMessageBubble
              message={msg}
              character={props.character}
              highlightQuery={props.highlightQuery}
              copied={props.copiedId === msg.id}
              onCopy={props.onCopy}
              onSaveEdit={props.onSaveEdit}
              onDelete={props.onDelete}
              onRetry={props.onRetry}
              onRegenerate={props.onRegenerate}
              locale={locale}
              attachmentUrls={props.attachmentUrls}
              onSpeak={props.onSpeak}
              speaking={props.speaking}
            />
          </div>
        );
      })}
      <div ref={props.endRef} />
    </section>
  );
}
