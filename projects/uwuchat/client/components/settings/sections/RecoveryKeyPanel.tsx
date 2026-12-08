import { useTranslation } from "react-i18next";
import RecoveryKeyReveal from "../../auth/RecoveryKeyReveal";
import { useRecoveryKeySettings } from "../../../hooks/useRecoveryKeySettings";
import { RECOVERY_SKIP_KEY } from "../../setup/RecoveryKeyStep";
import RecoveryKeyCredentialForm from "./RecoveryKeyCredentialForm";
import RecoveryKeyMessage from "./RecoveryKeyMessage";
import RecoveryKeyStatus from "./RecoveryKeyStatus";
import styles from "./RecoveryKeyPanel.module.css";

function wasSkippedDuringSetup(): boolean {
  try {
    return localStorage.getItem(RECOVERY_SKIP_KEY) === "1";
  } catch {
    return false;
  }
}

export default function RecoveryKeyPanel() {
  const { t } = useTranslation();
  const recovery = useRecoveryKeySettings();
  if (recovery.keyOnce) return <RecoveryKeyReveal recoveryKey={recovery.keyOnce} onDone={recovery.clearKey} />;
  const enabled = recovery.status?.enabled ?? false;
  if (enabled) {
    try {
      localStorage.removeItem(RECOVERY_SKIP_KEY);
    } catch {
      /* reminder flag already gone — nothing to clear */
    }
  }
  const showReminder = !enabled && !recovery.loading && wasSkippedDuringSetup();
  return (
    <section className={styles.panel} aria-labelledby="recovery-key-heading">
      <h6 id="recovery-key-heading">{t("settings.account.recovery_key.title")}</h6>
      {showReminder && (
        <p className={styles.note} role="note">
          <strong>{t("settings.account.recovery_key.reminder_title")}</strong>
          {": "}
          {t("settings.account.recovery_key.reminder_body")}
        </p>
      )}
      <p>{t("settings.account.recovery_key.description")}</p>
      <p className={styles.note} role="note">{t("settings.account.recovery_key.storage_note")}</p>
      <RecoveryKeyStatus status={recovery.status} loading={recovery.loading} />
      <RecoveryKeyCredentialForm recovery={recovery} />
      <RecoveryKeyMessage error={recovery.error} notice={recovery.notice} />
    </section>
  );
}
