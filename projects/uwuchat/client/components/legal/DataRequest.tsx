/**
 * UwUChat — Self-service data export & erasure page (/data-request).
 *
 * Zero-retention first: any Browser Mode user can inspect, export, or
 * permanently wipe all browser-local UwUChat data (IndexedDB + settings)
 * right here in one click. Legacy authenticated server accounts retain
 * self-service deletion too (see DataRequestAccount).
 */

import { useEffect, useState } from "react";
import { Download, HardDrive, Trash2 } from "lucide-react";
import { useTranslation } from "react-i18next";
import {
  clearAllBrowserUwUChatData,
  estimateBrowserUwUChatBytes,
  exportBrowserWorkspaceJson,
} from "../../hooks/useLocalWorkspace";
import { estimateQuota } from "../../local_workspace/workspaceStore";
import { PublicShell } from "../layout/PublicShell";
import DataRequestAccount from "./DataRequestAccount";
import styles from "./LegalPage.module.css";

interface LocalSummary {
  bytes: number;
  characterCount: number;
  messageCount: number;
}

interface QuotaSummary {
  quota?: number;
  usage?: number;
}

export default function DataRequest() {
  const { t } = useTranslation();
  const [summary, setSummary] = useState<LocalSummary | null>(null);
  const [quotaInfo, setQuotaInfo] = useState<QuotaSummary | null>(null);
  const [localNotice, setLocalNotice] = useState("");

  const refreshSummary = async () => {
    try {
      const [bytesEst, quotaEst] = await Promise.all([
        estimateBrowserUwUChatBytes(),
        estimateQuota(),
      ]);
      setSummary(bytesEst);
      setQuotaInfo(quotaEst);
    } catch {
      setSummary({ bytes: 0, characterCount: 0, messageCount: 0 });
      setQuotaInfo(null);
    }
  };

  useEffect(() => {
    void refreshSummary();
  }, []);

  const handleLocalExport = async () => {
    const blob = new Blob([await exportBrowserWorkspaceJson(false)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "uwuchat-browser-data-export.json";
    a.click();
    URL.revokeObjectURL(url);
    setLocalNotice(t("dataRequest.notice_exported"));
  };

  const handleLocalWipe = async () => {
    await clearAllBrowserUwUChatData();
    await refreshSummary();
    setLocalNotice(t("dataRequest.notice_wiped"));
  };

  const kb = summary ? (summary.bytes / 1024).toFixed(1) : "0.0";
  const hasQuota =
    typeof quotaInfo?.quota === "number" &&
    quotaInfo.quota > 0 &&
    typeof quotaInfo.usage === "number";
  const usedMb = hasQuota
    ? ((quotaInfo.usage ?? 0) / (1024 * 1024)).toFixed(1)
    : "";
  const totalMb = hasQuota
    ? ((quotaInfo.quota ?? 0) / (1024 * 1024)).toFixed(0)
    : "";

  return (
    <PublicShell stickyFooter={false}>
      <div className={styles.page}>
        <article className={`${styles.card} ${styles.prose}`}>
          <h1>{t("dataRequest.title")}</h1>
          <p>{t("dataRequest.intro")}</p>

          <div className={styles.infoBox}>
            <h2 style={{ marginTop: 0 }}>
              <HardDrive size={18} style={{ verticalAlign: "-3px" }} />{" "}
              {t("dataRequest.local_title")}
            </h2>
            <p>
              {summary
                ? t("dataRequest.local_summary", {
                    chars: summary.characterCount,
                    msgs: summary.messageCount,
                    kb,
                  })
                : t("dataRequest.local_loading")}
            </p>
            {hasQuota && (
              <p>
                {t("dataRequest.quota_summary", {
                  defaultValue:
                    "Browser storage quota: {{used}} MB used of {{total}} MB.",
                  used: usedMb,
                  total: totalMb,
                })}
              </p>
            )}
            <div className={styles.actions}>
              <button
                type="button"
                className={styles.btnPrimary}
                onClick={handleLocalExport}
              >
                <Download size={15} /> {t("dataRequest.export_btn")}
              </button>
              <button
                type="button"
                className={styles.btnDanger}
                onClick={handleLocalWipe}
              >
                <Trash2 size={15} /> {t("dataRequest.wipe_btn")}
              </button>
            </div>
            {localNotice && <p role="status">{localNotice}</p>}
          </div>

          <hr />

          <DataRequestAccount />
        </article>
      </div>
    </PublicShell>
  );
}
