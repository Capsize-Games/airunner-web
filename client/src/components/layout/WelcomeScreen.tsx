// ── Welcome Screen ──────────────────────────────────────────────────────
import LucideIcon from "../shared/LucideIcon";
import styles from "./WelcomeScreen.module.css";

interface Props {
  onOpenChat: () => void;
}

export default function WelcomeScreen({ onOpenChat }: Props) {
  return (
    <div className={"flex-grow-1 d-flex flex-column align-items-center justify-content-center text-theme-secondary user-select-none " + styles.outer}>
      <div className={"d-flex flex-column align-items-center " + styles.logoWrap}>
        <img
          src="/favicon.svg"
          alt="AI Runner"
          className={styles.logo}
        />
        <h2 className={styles.title}>
          AI Runner
        </h2>
        <p className={styles.subtitle}>
          Open a panel from the sidebar to get started.
        </p>
      </div>

      <div className={"d-flex flex-column w-100 " + styles.buttons}>
        <button
          type="button"
          onClick={onOpenChat}
          className={styles.cardBtn}
        >
          <span className={styles.icon}>
            <LucideIcon name="bot-message-square" size={20} />
          </span>
          <div className={"d-flex flex-column " + styles.btnHintWrap}>
            <span className={styles.btnLabel}>
              Chat
            </span>
            <span className={styles.btnHint}>
              Talk to a local LLM
            </span>
          </div>
        </button>
      </div>
    </div>
  );
}
