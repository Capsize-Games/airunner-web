import { useState } from "react";
import { ShieldCheck } from "lucide-react";
import styles from "./LocalChatWorkspace.module.css";

interface Props {
  onAccept: () => void;
}

export default function ConsentGateModal({ onAccept }: Props) {
  const [isAdult, setIsAdult] = useState(false);
  const [knowsAi, setKnowsAi] = useState(false);
  const [agreedTerms, setAgreedTerms] = useState(false);
  const ready = isAdult && knowsAi && agreedTerms;

  return (
    <div className={styles.modalBackdrop} role="dialog" aria-modal="true">
      <div className={styles.modalCard}>
        <h2 className={styles.modalTitle}>
          <ShieldCheck size={20} style={{ verticalAlign: "-3px" }} /> Before
          you start
        </h2>
        <p className={styles.modalDesc}>
          UwUChat runs privately in your browser with zero account creation and
          zero server-side chat storage. Confirm these three items once — your
          acknowledgement stays strictly on your device.
        </p>

        <label className={styles.field} style={{ flexDirection: "row", alignItems: "flex-start", gap: 10 }}>
          <input
            type="checkbox"
            checked={isAdult}
            onChange={(e) => setIsAdult(e.target.checked)}
          />
          <span>I confirm that I am at least <strong>18 years old</strong>.</span>
        </label>

        <label className={styles.field} style={{ flexDirection: "row", alignItems: "flex-start", gap: 10 }}>
          <input
            type="checkbox"
            checked={knowsAi}
            onChange={(e) => setKnowsAi(e.target.checked)}
          />
          <span>
            I understand all characters are <strong>AI-generated software</strong>{" "}
            for entertainment only — not real people or licensed medical, mental
            health, legal, or financial professionals.
          </span>
        </label>

        <label className={styles.field} style={{ flexDirection: "row", alignItems: "flex-start", gap: 10 }}>
          <input
            type="checkbox"
            checked={agreedTerms}
            onChange={(e) => setAgreedTerms(e.target.checked)}
          />
          <span>
            I agree to the{" "}
            <a href="/terms" target="_blank" rel="noreferrer">
              Terms of Service
            </a>{" "}
            and{" "}
            <a href="/privacy" target="_blank" rel="noreferrer">
              Privacy Policy
            </a>
            , and understand my chats and API keys live only in my browser&apos;s
            local storage unless I export a backup.
          </span>
        </label>

        <div className={styles.modalFooter}>
          <a href="/" className={styles.ghostBtn}>
            Back to Home
          </a>
          <button
            type="button"
            className={styles.sendBtn}
            disabled={!ready}
            onClick={onAccept}
          >
            Enter Private Chat
          </button>
        </div>
      </div>
    </div>
  );
}
