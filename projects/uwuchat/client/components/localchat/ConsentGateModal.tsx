import { useState } from "react";
import { ShieldCheck } from "lucide-react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import styles from "./LocalChatWorkspace.module.css";

interface Props {
  onAccept: () => void;
}

export default function ConsentGateModal({ onAccept }: Props) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [isAdult, setIsAdult] = useState(false);
  const [knowsAi, setKnowsAi] = useState(false);
  const [agreedTerms, setAgreedTerms] = useState(false);
  const ready = isAdult && knowsAi && agreedTerms;

  return (
    <div className={styles.modalBackdrop} role="dialog" aria-modal="true">
      <div className={styles.modalCard}>
        <h2 className={styles.modalTitle}>
          <ShieldCheck size={20} style={{ verticalAlign: "-3px" }} />{" "}
          {t("localChat.consent.title")}
        </h2>
        <p className={styles.modalDesc}>{t("localChat.consent.desc")}</p>

        <label
          className={styles.field}
          style={{ flexDirection: "row", alignItems: "flex-start", gap: 10 }}
        >
          <input
            type="checkbox"
            checked={isAdult}
            onChange={(e) => setIsAdult(e.target.checked)}
          />
          <span>{t("localChat.consent.check_adult")}</span>
        </label>

        <label
          className={styles.field}
          style={{ flexDirection: "row", alignItems: "flex-start", gap: 10 }}
        >
          <input
            type="checkbox"
            checked={knowsAi}
            onChange={(e) => setKnowsAi(e.target.checked)}
          />
          <span>{t("localChat.consent.check_ai")}</span>
        </label>

        <label
          className={styles.field}
          style={{ flexDirection: "row", alignItems: "flex-start", gap: 10 }}
        >
          <input
            type="checkbox"
            checked={agreedTerms}
            onChange={(e) => setAgreedTerms(e.target.checked)}
          />
          <span>
            {t("localChat.consent.check_terms_prefix")}{" "}
            <a href="/terms" target="_blank" rel="noreferrer">
              {t("localChat.consent.terms_link")}
            </a>{" "}
            {t("localChat.consent.and_word")}{" "}
            <a href="/privacy" target="_blank" rel="noreferrer">
              {t("localChat.consent.privacy_link")}
            </a>
            {t("localChat.consent.check_terms_suffix")}
          </span>
        </label>

        <div className={styles.modalFooter}>
          <a
            href="/"
            className={styles.ghostBtn}
            onClick={(e) => {
              e.preventDefault();
              navigate("/");
            }}
          >
            {t("localChat.consent.back_home")}
          </a>
          <button
            type="button"
            className={styles.sendBtn}
            disabled={!ready}
            onClick={onAccept}
          >
            {t("localChat.consent.enter_chat")}
          </button>
        </div>
      </div>
    </div>
  );
}
