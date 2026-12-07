/**
 * UwUChat — Self-service data export & erasure page (/data-request).
 *
 * Zero-retention first: any Browser Mode user can inspect, export, or
 * permanently wipe all uwuchat_local_v1_* data right here in one click.
 * Legacy authenticated server accounts retain self-service deletion too.
 */

import { useState } from "react";
import { Download, HardDrive, Trash2 } from "lucide-react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../../hooks/useAuth";
import {
  clearAllBrowserUwUChatData,
  estimateBrowserUwUChatBytes,
  exportBrowserWorkspaceJson,
} from "../../hooks/useLocalWorkspace";
import { PublicShell } from "../layout/PublicShell";
import styles from "./LegalPage.module.css";

export default function DataRequest() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { user, isAuthenticated, deleteAccount, accessToken } = useAuth();
  const [summary, setSummary] = useState(estimateBrowserUwUChatBytes);
  const [localNotice, setLocalNotice] = useState("");
  const [confirming, setConfirming] = useState(false);
  const [password, setPassword] = useState("");
  const [isDeleting, setIsDeleting] = useState(false);
  const [deleted, setDeleted] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isExporting, setIsExporting] = useState(false);

  const handleLocalExport = () => {
    const blob = new Blob([exportBrowserWorkspaceJson(false)], {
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

  const handleLocalWipe = () => {
    clearAllBrowserUwUChatData();
    setSummary(estimateBrowserUwUChatBytes());
    setLocalNotice(t("dataRequest.notice_wiped"));
  };

  const handleServerExport = async () => {
    setError(null);
    setIsExporting(true);
    try {
      if (!accessToken) throw new Error(t("dataRequest.not_authenticated"));
      const res = await fetch("/api/v1/auth/data-export", {
        headers: { Authorization: `Bearer ${accessToken}` },
      });
      if (!res.ok) throw new Error(t("dataRequest.export_failed"));
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "uwuchat-account-export.json";
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : t("dataRequest.export_failed"),
      );
    } finally {
      setIsExporting(false);
    }
  };

  const handleDeleteAccount = async () => {
    setError(null);
    setIsDeleting(true);
    try {
      await deleteAccount(password);
      setDeleted(true);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : t("dataRequest.delete_failed"),
      );
      setIsDeleting(false);
      setConfirming(false);
    }
  };

  const kb = (summary.bytes / 1024).toFixed(1);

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
              {t("dataRequest.local_summary", {
                chars: summary.characterCount,
                msgs: summary.messageCount,
                kb,
              })}
            </p>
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

          <h2>{t("dataRequest.legacy_title")}</h2>
          {deleted ? (
            <div className={styles.infoBox}>
              <p>{t("dataRequest.deleted_notice")}</p>
              <button
                type="button"
                className={styles.btnSecondary}
                onClick={() => navigate("/")}
              >
                {t("dataRequest.return_home")}
              </button>
            </div>
          ) : isAuthenticated && user ? (
            <>
              <p>{t("dataRequest.signed_in_as", { email: user.email })}</p>
              {error && (
                <div className={styles.warnBox} role="alert">
                  {error}
                </div>
              )}
              <div className={styles.actions}>
                <button
                  type="button"
                  className={styles.btnSecondary}
                  disabled={isExporting}
                  onClick={handleServerExport}
                >
                  {isExporting
                    ? t("dataRequest.exporting")
                    : t("dataRequest.export_account_btn")}
                </button>
                {!confirming && (
                  <button
                    type="button"
                    className={styles.btnDanger}
                    onClick={() => setConfirming(true)}
                  >
                    {t("dataRequest.delete_account_btn")}
                  </button>
                )}
              </div>
              {confirming && (
                <div className={styles.warnBox}>
                  <p>{t("dataRequest.confirm_delete_prompt")}</p>
                  <input
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder={t("dataRequest.password_placeholder")}
                    style={{
                      padding: "8px 10px",
                      borderRadius: 8,
                      border: "1px solid rgba(148,163,184,0.3)",
                      background: "#070b17",
                      color: "#fff",
                      marginBottom: 10,
                    }}
                  />
                  <div className={styles.actions}>
                    <button
                      type="button"
                      className={styles.btnSecondary}
                      disabled={isDeleting}
                      onClick={() => setConfirming(false)}
                    >
                      {t("dataRequest.cancel_btn")}
                    </button>
                    <button
                      type="button"
                      className={styles.btnDanger}
                      disabled={isDeleting}
                      onClick={handleDeleteAccount}
                    >
                      {isDeleting
                        ? t("dataRequest.deleting")
                        : t("dataRequest.confirm_delete_btn")}
                    </button>
                  </div>
                </div>
              )}
            </>
          ) : (
            <>
              <p>{t("dataRequest.contact_desc")}</p>
              <div className={styles.actions}>
                <a
                  href="mailto:privacy@uwuchat.com?subject=UwUChat%20Privacy%20%2F%20Data%20Request"
                  className={styles.btnSecondary}
                >
                  {t("dataRequest.email_btn")}
                </a>
                <a
                  href="/privacy"
                  className={styles.btnSecondary}
                  onClick={(e) => {
                    e.preventDefault();
                    navigate("/privacy");
                  }}
                >
                  {t("dataRequest.privacy_btn")}
                </a>
              </div>
              <p>{t("dataRequest.response_time")}</p>
            </>
          )}
        </article>
      </div>
    </PublicShell>
  );
}
