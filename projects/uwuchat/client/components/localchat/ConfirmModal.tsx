import { useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";
import styles from "./LocalChatWorkspace.module.css";

interface Props {
  title: string;
  body: string;
  confirmLabel: string;
  onConfirm: () => void;
  onCancel: () => void;
}

export default function ConfirmModal(props: Props) {
  const { t } = useTranslation();
  const cancelRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    cancelRef.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") props.onCancel();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [props]);

  return (
    <div
      className={styles.modalBackdrop}
      role="presentation"
      onClick={props.onCancel}
    >
      <div
        className={styles.modalCard}
        role="alertdialog"
        aria-modal="true"
        aria-label={props.title}
        onClick={(e) => e.stopPropagation()}
      >
        <h2 className={styles.modalTitle}>{props.title}</h2>
        <p className={styles.modalDesc}>{props.body}</p>
        <div className={styles.modalFooter}>
          <button
            ref={cancelRef}
            type="button"
            className={styles.ghostBtn}
            onClick={props.onCancel}
          >
            {t("common.cancel")}
          </button>
          <button
            type="button"
            className={`${styles.ghostBtn} ${styles.dangerBtn}`}
            onClick={props.onConfirm}
          >
            {props.confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}
