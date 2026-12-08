import { useTranslation } from "react-i18next";

interface Props {
  lastSyncedAt: string;
  pendingCount: number;
  conflictCount: number;
  enabled: boolean;
}

export default function SyncStatusPanel(props: Props) {
  const { t } = useTranslation();
  return (
    <section aria-label={t("localChat.sync.status_label")}>
      <p role="status">
        {props.enabled
          ? t("localChat.sync.last_synced", {
              when: props.lastSyncedAt || t("localChat.sync.never"),
            })
          : t("localChat.sync.opt_in_hint")}
      </p>
      <p>
        {t("localChat.sync.pending", { count: props.pendingCount })} ·{" "}
        {t("localChat.sync.conflicts", { count: props.conflictCount })}
      </p>
    </section>
  );
}
