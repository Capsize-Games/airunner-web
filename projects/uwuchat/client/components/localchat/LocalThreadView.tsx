import type { RefObject } from "react";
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
}

export default function LocalThreadView(props: Props) {
  return (
    <section className={styles.messages} aria-label="Conversation">
      {props.messages.map((msg) => (
        <LocalMessageBubble
          key={msg.id}
          message={msg}
          character={props.character}
          highlightQuery={props.highlightQuery}
          copied={props.copiedId === msg.id}
          onCopy={props.onCopy}
          onSaveEdit={props.onSaveEdit}
          onDelete={props.onDelete}
          onRetry={props.onRetry}
          onRegenerate={props.onRegenerate}
        />
      ))}
      <div ref={props.endRef} />
    </section>
  );
}
