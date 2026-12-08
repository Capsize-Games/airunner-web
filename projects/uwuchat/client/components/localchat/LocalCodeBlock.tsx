import { isValidElement, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { copyTextToClipboard } from "../../local_workspace/messageOps";
import styles from "./LocalChatWorkspace.module.css";

export function extractCodeText(node: ReactNode): string {
  if (typeof node === "string" || typeof node === "number") {
    return String(node);
  }
  if (Array.isArray(node)) {
    return node.map(extractCodeText).join("");
  }
  if (isValidElement<{ children?: ReactNode }>(node)) {
    return extractCodeText(node.props.children);
  }
  return "";
}

export default function LocalCodeBlock({ children }: { children: ReactNode }) {
  const { t } = useTranslation();
  const [done, setDone] = useState(false);
  const codeText = extractCodeText(children);

  return (
    <div className={styles.codeBlockWrap}>
      <pre>{children}</pre>
      <button
        type="button"
        className={styles.ghostBtn}
        aria-label={t("localChat.ux.copy_code")}
        onClick={() => {
          void copyTextToClipboard(codeText).then((ok) => {
            if (!ok) return;
            setDone(true);
            window.setTimeout(() => setDone(false), 1200);
          });
        }}
      >
        {done ? t("localChat.ux.copied") : t("localChat.ux.copy_code")}
      </button>
    </div>
  );
}
