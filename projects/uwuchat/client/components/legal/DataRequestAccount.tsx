/**
 * Legacy authenticated-account section of `/data-request`.
 *
 * Untouched by the `/chat` IndexedDB work: server export and account
 * deletion go through the authenticated API, never browser storage.
 */

import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../../hooks/useAuth";
import styles from "./LegalPage.module.css";

export default function DataRequestAccount() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { user, isAuthenticated, deleteAccount, accessToken } = useAuth();
  const [confirming, setConfirming] = useState(false);
  const [password, setPassword] = useState("");
  const [isDeleting, setIsDeleting] = useState(false);
  const [deleted, setDeleted] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isExporting, setIsExporting] = useState(false);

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

  return (
    <>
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
    </>
  );
}
