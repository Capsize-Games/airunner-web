import { useState } from "react";
import { useTranslation } from "react-i18next";
import type { UserPersona } from "../../local_workspace/types";
import styles from "./LocalChatWorkspace.module.css";

interface Props {
  initial: UserPersona;
  onSave: (next: UserPersona) => void;
  onClose: () => void;
}

export default function LocalPersonaModal({ initial, onSave, onClose }: Props) {
  const { t } = useTranslation();
  const [persona, setPersona] = useState<UserPersona>(initial);

  return (
    <div
      className={styles.modalBackdrop}
      role="presentation"
      onClick={onClose}
    >
      <div
        className={styles.modalCard}
        role="dialog"
        aria-modal="true"
        aria-label={t("localChat.ux.persona_title")}
        onClick={(e) => e.stopPropagation()}
      >
        <h2 className={styles.modalTitle}>{t("localChat.ux.persona_title")}</h2>
        <p className={styles.modalDesc}>{t("localChat.ux.persona_desc")}</p>
        <label className={styles.field}>
          {t("localChat.ux.persona_name")}
          <input
            className={styles.input}
            value={persona.displayName}
            onChange={(e) => setPersona({ ...persona, displayName: e.target.value })}
          />
        </label>
        <label className={styles.field}>
          {t("localChat.ux.persona_pronouns")}
          <input
            className={styles.input}
            value={persona.pronouns}
            onChange={(e) => setPersona({ ...persona, pronouns: e.target.value })}
          />
        </label>
        <label className={styles.field}>
          {t("localChat.ux.persona_note")}
          <input
            className={styles.input}
            value={persona.note}
            onChange={(e) => setPersona({ ...persona, note: e.target.value })}
          />
        </label>
        <div className={styles.modalFooter}>
          <button type="button" className={styles.ghostBtn} onClick={onClose}>
            {t("common.cancel")}
          </button>
          <button
            type="button"
            className={styles.sendBtn}
            onClick={() => {
              onSave(persona);
              onClose();
            }}
          >
            {t("common.save")}
          </button>
        </div>
      </div>
    </div>
  );
}
