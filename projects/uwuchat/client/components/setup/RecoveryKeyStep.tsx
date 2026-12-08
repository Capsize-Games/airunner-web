import { useState } from "react";
import { useTranslation } from "react-i18next";
import RecoveryKeyReveal from "../auth/RecoveryKeyReveal";
import { useRecoveryKeySettings } from "../../hooks/useRecoveryKeySettings";
import {
  RECOVERY_SKIP_KEY,
  useRecoveryKeyReminder,
} from "../../hooks/useRecoveryKeyReminder";
import RecoveryKeyCredentialForm from "../settings/sections/RecoveryKeyCredentialForm";
import RecoveryKeyMessage from "../settings/sections/RecoveryKeyMessage";
import { WizardButton } from "./WizardButton";
import styles from "./RecoveryKeyStep.module.css";

export { RECOVERY_SKIP_KEY };

interface Props {
  onDone: () => void;
  onSkip: () => void;
}

export function RecoveryKeyStep({ onDone, onSkip }: Props) {
  const { t } = useTranslation();
  const recovery = useRecoveryKeySettings();
  const reminder = useRecoveryKeyReminder(recovery.status?.enabled ?? false);
  const [acked, setAcked] = useState(false);
  if (recovery.keyOnce) {
    const saved = () => {
      recovery.clearKey();
      reminder.clearSkipped();
      onDone();
    };
    return <RecoveryKeyReveal recoveryKey={recovery.keyOnce} onDone={saved} />;
  }
  const skip = () => {
    reminder.markSkipped();
    onSkip();
  };
  return (
    <div className={styles.wrap}>
      <p className={styles.desc}>{t("setup.steps.recovery_desc")}</p>
      <p className={styles.note} role="note">
        {t("setup.steps.recovery_loss_note")}
      </p>
      {recovery.status?.enabled ? (
        <WizardButton variant="primary" size="lg" onClick={onDone}>
          {t("setup.steps.done")}
        </WizardButton>
      ) : (
        <>
          <h3 className={styles.subhead}>
            {t("setup.steps.recovery_create")}
          </h3>
          <RecoveryKeyCredentialForm recovery={recovery} />
          <RecoveryKeyMessage error={recovery.error} notice={recovery.notice} />
          <label className={styles.ack}>
            <input type="checkbox" checked={acked}
              onChange={(e) => setAcked(e.target.checked)} />
            {t("setup.steps.recovery_skip_ack")}
          </label>
          <div className={styles.btnRow}>
            <WizardButton variant="secondary" size="lg" onClick={skip} disabled={!acked}>
              {t("setup.steps.recovery_skip")}
            </WizardButton>
          </div>
        </>
      )}
    </div>
  );
}
