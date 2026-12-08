import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowDown } from "lucide-react";
import { useTranslation } from "react-i18next";
import { useAutoScroll } from "@/hooks/useAutoScroll";
import { formatGapLabel, isTimeGap } from "../../local_workspace/timeDividers";
import { messageText } from "../../local_workspace/types";
import type { LocalCharacter, LocalMessage } from "../../local_workspace/types";
import type { VoiceBackendKind } from "../../local_workspace/voice";
import styles from "./LocalChatWorkspace.module.css";
import LocalMessageBubble from "./LocalMessageBubble";

interface Props {
  messages: LocalMessage[];
  character: LocalCharacter;
  highlightQuery: string;
  copiedId: string;
  streaming?: boolean;
  showSearch?: boolean;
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

export default function LocalThreadView(props: Props) {
  const { t, i18n } = useTranslation();
  const locale = props.locale ?? i18n.language;
  const scrollRef = useRef<HTMLDivElement>(null);
  const [showJump, setShowJump] = useState(false);

  const lastMsg = props.messages[props.messages.length - 1];
  const lastContent = lastMsg
    ? `${lastMsg.id}:${messageText(lastMsg).length}:${lastMsg.reasoning?.length ?? 0}`
    : "";

  const { scrollToBottom, handleScroll } = useAutoScroll(
    scrollRef,
    Boolean(props.streaming && !props.showSearch),
    false,
    [props.messages.length, lastContent, props.character.id],
  );

  const checkPinned = useCallback(() => {
    const el = scrollRef.current;
    if (!el) return;
    const away = el.scrollHeight - el.scrollTop - el.clientHeight >= 40;
    setShowJump(away);
  }, []);

  useEffect(() => {
    setShowJump(false);
    scrollToBottom();
    handleScroll();
  }, [props.character.id, scrollToBottom, handleScroll]);

  useEffect(() => {
    checkPinned();
  }, [props.messages.length, lastContent, checkPinned]);

  return (
    <section
      ref={scrollRef}
      className={styles.messages}
      aria-label="Conversation"
      onScroll={() => {
        handleScroll();
        checkPinned();
      }}
    >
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
              onStopSpeech={props.onStopSpeech}
              speaking={props.speaking}
              voiceBackend={props.voiceBackend}
            />
          </div>
        );
      })}
      {showJump && (
        <button
          type="button"
          className={`${styles.ghostBtn} ${styles.jumpPill}`}
          onClick={() => {
            scrollToBottom();
            handleScroll();
            setShowJump(false);
          }}
        >
          <ArrowDown size={13} /> {t("localChat.ux.jump_latest")}
        </button>
      )}
    </section>
  );
}
