/**
 * UwUChat — Self-service data export & erasure page (/data-request).
 *
 * Zero-retention first: any Browser Mode user can inspect, export, or
 * permanently wipe all uwuchat_local_v1_* data right here in one click.
 * Legacy authenticated server accounts retain self-service deletion too.
 */

import { useState } from "react";
import { Download, HardDrive, Trash2 } from "lucide-react";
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
    setLocalNotice(
      "Downloaded your browser-local data (API keys excluded for safety).",
    );
  };

  const handleLocalWipe = () => {
    clearAllBrowserUwUChatData();
    setSummary(estimateBrowserUwUChatBytes());
    setLocalNotice(
      "All UwUChat browser localStorage & sessionStorage data has been permanently erased.",
    );
  };

  const handleServerExport = async () => {
    setError(null);
    setIsExporting(true);
    try {
      if (!accessToken) throw new Error("Not authenticated");
      const res = await fetch("/api/v1/auth/data-export", {
        headers: { Authorization: `Bearer ${accessToken}` },
      });
      if (!res.ok) throw new Error("Failed to export account data.");
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "uwuchat-account-export.json";
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Export failed.");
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
      setError(err instanceof Error ? err.message : "Deletion failed.");
      setIsDeleting(false);
      setConfirming(false);
    }
  };

  const kb = (summary.bytes / 1024).toFixed(1);

  return (
    <PublicShell stickyFooter={false}>
      <div className={styles.page}>
        <article className={`${styles.card} ${styles.prose}`}>
          <h1>Your Data &amp; Privacy Controls</h1>
          <p>
            UwUChat is built for <strong>zero server-side chat retention</strong>.
            In Browser Mode (<code>uwuchat.com/chat</code>), Capsize LLC does
            not hold a copy of your chats, characters, or API keys — everything
            lives exclusively inside your browser&apos;s storage.
          </p>

          <div className={styles.infoBox}>
            <h2 style={{ marginTop: 0 }}>
              <HardDrive size={18} style={{ verticalAlign: "-3px" }} />{" "}
              Browser-Local Data on This Device
            </h2>
            <p>
              Currently stored in this browser:{" "}
              <strong>{summary.characterCount}</strong> character(s),{" "}
              <strong>{summary.messageCount}</strong> message(s) (~
              <strong>{kb} KB</strong>).
            </p>
            <div className={styles.actions}>
              <button
                type="button"
                className={styles.btnPrimary}
                onClick={handleLocalExport}
              >
                <Download size={15} /> Export Browser Data (.json)
              </button>
              <button
                type="button"
                className={styles.btnDanger}
                onClick={handleLocalWipe}
              >
                <Trash2 size={15} /> Permanently Wipe Browser Data
              </button>
            </div>
            {localNotice && <p role="status">{localNotice}</p>}
          </div>

          <hr />

          <h2>Legacy / Self-Hosted Accounts &amp; Privacy Inquiries</h2>
          {deleted ? (
            <div className={styles.infoBox}>
              <p>
                Your legacy account has been deleted. Contact{" "}
                <a href="mailto:privacy@uwuchat.com">privacy@uwuchat.com</a>{" "}
                with any follow-up questions.
              </p>
              <button
                type="button"
                className={styles.btnSecondary}
                onClick={() => navigate("/")}
              >
                Return Home
              </button>
            </div>
          ) : isAuthenticated && user ? (
            <>
              <p>
                Signed in to a local/legacy server account as{" "}
                <strong>{user.email}</strong>.
              </p>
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
                  {isExporting ? "Exporting…" : "Export Account Data"}
                </button>
                {!confirming && (
                  <button
                    type="button"
                    className={styles.btnDanger}
                    onClick={() => setConfirming(true)}
                  >
                    Delete Server Account
                  </button>
                )}
              </div>
              {confirming && (
                <div className={styles.warnBox}>
                  <p>Enter your password to permanently delete this account:</p>
                  <input
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Current password"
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
                      Cancel
                    </button>
                    <button
                      type="button"
                      className={styles.btnDanger}
                      disabled={isDeleting}
                      onClick={handleDeleteAccount}
                    >
                      {isDeleting ? "Deleting…" : "Confirm Permanent Delete"}
                    </button>
                  </div>
                </div>
              )}
            </>
          ) : (
            <>
              <p>
                Under GDPR (Art. 15–17), UK GDPR, CCPA/CPRA, and the Colorado
                Privacy Act, if you ever created a legacy account or emailed us
                and want access or erasure, email us directly:
              </p>
              <div className={styles.actions}>
                <a
                  href="mailto:privacy@uwuchat.com?subject=UwUChat%20Privacy%20%2F%20Data%20Request"
                  className={styles.btnSecondary}
                >
                  Email privacy@uwuchat.com
                </a>
                <a href="/privacy" className={styles.btnSecondary}>
                  Read Privacy Policy
                </a>
              </div>
              <p>We respond to all privacy inquiries within 30 days.</p>
            </>
          )}
        </article>
      </div>
    </PublicShell>
  );
}
