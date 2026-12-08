import { useEffect, useRef } from "react";
import { ImagePlus, Mic, MicOff, Paperclip, RotateCcw, Send, Square, X } from "lucide-react";
import { useTranslation } from "react-i18next";
import styles from "./LocalChatWorkspace.module.css";

interface PendingFile {
  id: string;
  name: string;
  mime: string;
  url: string;
}

interface Props {
  characterName: string;
  modelLabel: string;
  draft: string;
  setDraft: (v: string) => void;
  streaming: boolean;
  sendBlocked?: boolean;
  onSend: () => void;
  onStop: () => void;
  onRetry: () => void;
  onOpenProvider: () => void;
  pending: PendingFile[];
  onPickFiles: (files: FileList | File[]) => void;
  onRemovePending: (id: string) => void;
  onPasteFiles: (files: File[]) => void;
  micOn: boolean;
  browserVoice: boolean;
  onMicToggle: () => void;
  voiceLabel: string;
  onGenerateImage: () => void;
  onCancelImage: () => void;
  imageBusy: boolean;
  imageProgress: number | null;
}

export default function LocalChatComposer(props: Props) {
  const { t } = useTranslation();
  const areaRef = useRef<HTMLTextAreaElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const el = areaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 180)}px`;
  }, [props.draft]);

  const progressText =
    props.imageProgress !== null ? `${Math.round(props.imageProgress)}%` : t("common.loading");

  return (
    <div
      className={styles.composerWrap}
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => {
        e.preventDefault();
        const files = [...(e.dataTransfer?.files ?? [])];
        if (files.length) props.onPasteFiles(files);
      }}
    >
      <div className={styles.composerBox}>
        {props.pending.length > 0 && (
          <div className={styles.pendingRow}>
            {props.pending.map((f) => (
              <span key={f.id} className={styles.pendingChip}>
                {f.mime.startsWith("image/") ? (
                  <img src={f.url} alt={f.name} className={styles.pendingThumb} />
                ) : null}
                <span className={styles.pendingName}>{f.name}</span>
                <button
                  type="button"
                  aria-label={t("localChat.attach.remove", { name: f.name })}
                  className={styles.ghostBtn}
                  onClick={() => props.onRemovePending(f.id)}
                >
                  ×
                </button>
              </span>
            ))}
          </div>
        )}
        <textarea
          ref={areaRef}
          className={styles.textarea}
          rows={2}
          value={props.draft}
          placeholder={t("localChat.composer.placeholder", {
            name: props.characterName,
          })}
          onChange={(e) => props.setDraft(e.target.value)}
          onPaste={(e) => {
            const files = [...(e.clipboardData?.files ?? [])];
            if (files.length) {
              e.preventDefault();
              props.onPasteFiles(files);
            }
          }}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              props.onSend();
            }
          }}
        />
        <div className={styles.composerFoot}>
          <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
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
              disabled={props.streaming || props.sendBlocked}
              onClick={props.onRetry}
              title={t("localChat.composer.retry_title")}
            >
              <RotateCcw size={13} /> {t("localChat.composer.retry_btn")}
            </button>
            <button
              type="button"
              className={styles.ghostBtn}
              onClick={() => fileRef.current?.click()}
              title={t("localChat.attach.pick_title")}
            >
              <Paperclip size={13} /> {t("localChat.attach.pick_btn")}
            </button>
            {props.imageBusy ? (
              <span className={styles.artProgressWrap} role="status">
                <span className={styles.artProgressText}>{progressText}</span>
                <button
                  type="button"
                  className={`${styles.ghostBtn} ${styles.dangerBtn}`}
                  onClick={props.onCancelImage}
                >
                  <X size={13} /> {t("common.cancel")}
                </button>
              </span>
            ) : (
              <button
                type="button"
                className={styles.ghostBtn}
                onClick={props.onGenerateImage}
                title={t("localChat.art.generate_title")}
              >
                <ImagePlus size={13} /> {t("localChat.art.generate_btn")}
              </button>
            )}
            <button
              type="button"
              className={styles.ghostBtn}
              aria-pressed={props.micOn}
              aria-label={props.voiceLabel}
              onClick={props.onMicToggle}
              title={props.voiceLabel}
            >
              {props.micOn ? <MicOff size={13} /> : <Mic size={13} />}
              {props.micOn
                ? t("localChat.voice.stop_btn")
                : props.browserVoice
                  ? t("localChat.voice.browser_tag")
                  : t("localChat.voice.mic_btn")}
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
              disabled={
                Boolean(props.sendBlocked) ||
                (!props.draft.trim() && props.pending.length === 0)
              }
              onClick={props.onSend}
            >
              <Send size={13} /> {t("localChat.composer.send_btn")}
            </button>
          )}
        </div>
      </div>
      <input
        ref={fileRef}
        type="file"
        hidden
        multiple
        accept="image/png,image/jpeg,image/webp,.txt,.md,.json"
        onChange={(e) => {
          if (e.target.files?.length) props.onPickFiles(e.target.files);
          e.target.value = "";
        }}
      />
    </div>
  );
}
