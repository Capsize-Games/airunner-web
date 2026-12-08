import { useEffect, useState } from "react";
import { Paperclip, Terminal } from "lucide-react";
import { useTranslation } from "react-i18next";
import {
  loadAttachmentObjectUrl,
  revokeObjectUrl,
} from "../../local_workspace/attachments";
import type { ImagePart, MessagePart } from "../../local_workspace/types";
import styles from "./LocalChatWorkspace.module.css";

const SAFE_LINK_RE = /^(https?:\/\/|mailto:)/i;

function StoredImagePart({
  part,
  overrideUrl,
}: {
  part: ImagePart;
  overrideUrl?: string;
}) {
  const { t } = useTranslation();
  const [loadedUrl, setLoadedUrl] = useState<string | null>(null);

  useEffect(() => {
    if (overrideUrl) return;
    let active = true;
    let owned = false;
    void loadAttachmentObjectUrl(part.blobId)
      .then((url) => {
        if (!active) {
          if (url) revokeObjectUrl(part.blobId);
          return;
        }
        if (url) {
          owned = true;
          setLoadedUrl(url);
        }
      })
      .catch(() => {
        // Attachment may have been pruned; ignore gracefully.
      });
    return () => {
      active = false;
      if (owned) revokeObjectUrl(part.blobId);
    };
  }, [overrideUrl, part.blobId]);

  const src = overrideUrl || loadedUrl;
  if (!src) return null;
  return (
    <img
      src={src}
      alt={part.name ?? t("localChat.attach.image_alt")}
      className={styles.attachedImage}
    />
  );
}

export default function LocalMessageParts({
  parts,
  attachmentUrls,
}: {
  parts: MessagePart[];
  attachmentUrls?: Record<string, string>;
}) {
  const { t } = useTranslation();

  return (
    <>
      {parts.map((part, idx) => {
        if (part.kind === "image") {
          return (
            <StoredImagePart
              key={`${part.blobId}-${idx}`}
              part={part}
              overrideUrl={attachmentUrls?.[part.blobId]}
            />
          );
        }
        if (part.kind === "file") {
          return (
            <div key={`${part.blobId}-${idx}`} className={styles.fileChip}>
              <Paperclip size={12} />
              <span>{part.name}</span>
              <span className={styles.fileMime}>{part.mime}</span>
            </div>
          );
        }
        if (part.kind === "tool_call") {
          return (
            <details key={`${part.callId}-call-${idx}`} className={styles.toolCard}>
              <summary>
                <Terminal size={12} style={{ verticalAlign: "-2px" }} />{" "}
                {t("localChat.commands.tool_call_label")}: {part.name}
              </summary>
              {part.args && <pre className={styles.toolBody}>{part.args}</pre>}
            </details>
          );
        }
        if (part.kind === "tool_result") {
          return (
            <details key={`${part.callId}-res-${idx}`} className={styles.toolCard}>
              <summary>
                <Terminal size={12} style={{ verticalAlign: "-2px" }} />{" "}
                {t("localChat.commands.tool_result_label")}: {part.name}
                {part.error ? ` (${part.error})` : ""}
              </summary>
              {part.output && <pre className={styles.toolBody}>{part.output}</pre>}
              {part.sources && part.sources.length > 0 && (
                <ul className={styles.toolSources}>
                  {part.sources
                    .filter((u) => SAFE_LINK_RE.test(u.trim()))
                    .map((url) => (
                      <li key={url}>
                        <a href={url} target="_blank" rel="noopener noreferrer">
                          {url}
                        </a>
                      </li>
                    ))}
                </ul>
              )}
            </details>
          );
        }
        return null;
      })}
    </>
  );
}
