import { useCallback, useEffect, useState } from "react";

export const RECOVERY_SKIP_KEY = "uwuchat_setup_recovery_skipped";

function readSkippedFlag(): boolean {
  try {
    return localStorage.getItem(RECOVERY_SKIP_KEY) === "1";
  } catch {
    return false;
  }
}

export function useRecoveryKeyReminder(enabled = false) {
  const [skipped, setSkipped] = useState<boolean>(() =>
    enabled ? false : readSkippedFlag(),
  );

  const markSkipped = useCallback(() => {
    try {
      localStorage.setItem(RECOVERY_SKIP_KEY, "1");
    } catch {
      /* storage full or blocked — the reminder just won't persist */
    }
    setSkipped(true);
  }, []);

  const clearSkipped = useCallback(() => {
    try {
      localStorage.removeItem(RECOVERY_SKIP_KEY);
    } catch {
      /* reminder flag already gone — nothing to clear */
    }
    setSkipped(false);
  }, []);

  useEffect(() => {
    if (enabled) {
      clearSkipped();
    }
  }, [enabled, clearSkipped]);

  return { skipped, markSkipped, clearSkipped };
}
