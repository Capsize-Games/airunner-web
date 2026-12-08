import type { FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { useEncryptionLocked } from "../../hooks/useEncryptionLocked";
import styles from "./EncryptionLockedGate.module.css";

export default function EncryptionLockedGate() {
  const { t } = useTranslation();
  const gate = useEncryptionLocked();
  if (!gate.locked) return null;

  const label =
    gate.kind === "unlock-secret"
      ? t("auth.locked.secret_label")
      : t("auth.locked.password_label");

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void gate.unlock();
  };

  return (
    <div className={styles.overlay} role="alertdialog"
      aria-labelledby="locked-title">
      <form className={styles.card} onSubmit={submit}>
        <h2 id="locked-title">{t("auth.locked.title")}</h2>
        <p>{t("auth.locked.description")}</p>
        <p className={styles.note}>{t("auth.locked.safe_note")}</p>
        <label className={styles.label} htmlFor="locked-secret">
          {label}
        </label>
        <input
          id="locked-secret"
          type="password"
          className={styles.input}
          value={gate.secret}
          onChange={(e) => gate.setSecret(e.target.value)}
          autoComplete="current-password"
          autoFocus
        />
        {gate.error && (
          <p className={styles.error} role="alert">
            {t("auth.locked.unlock_failed")}
          </p>
        )}
        <button
          type="submit"
          className={styles.submit}
          disabled={gate.busy || !gate.secret}
        >
          {gate.busy ? t("auth.locked.unlocking") : t("auth.locked.unlock")}
        </button>
      </form>
    </div>
  );
}
