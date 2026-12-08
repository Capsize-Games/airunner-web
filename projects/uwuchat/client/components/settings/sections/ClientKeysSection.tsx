import { useEffect, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { useAuth } from "../../../hooks/useAuth";
import { useLocalNode } from "../../../hooks/useLocalNode";
import { SettingsButton } from "../SettingsButton";
import styles from "./RecoveryKeyPanel.module.css";

interface ClientKeysStatus {
  migrated: boolean;
  migrated_at: string | null;
}

interface ClientKeysActionResult {
  migrated?: boolean;
  access_token?: string;
  refresh_token?: string;
}

const BASE = "/api/v1/auth/capsize/client-keys";

async function queryClientKeysStatus(token: string): Promise<ClientKeysStatus | null> {
  const res = await fetch(`${BASE}/status`, {
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
  });
  if (res.status === 404) return null;
  if (!res.ok) throw new Error("status-failed");
  return (await res.json()) as ClientKeysStatus;
}

async function postClientKeys(
  path: string,
  token: string,
  payload: Record<string, string>,
): Promise<ClientKeysActionResult> {
  const res = await fetch(`${BASE}${path}`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
    cache: "no-store",
    body: JSON.stringify(payload),
  });
  const body = (await res.json().catch(() => ({}))) as ClientKeysActionResult & { detail?: string };
  if (!res.ok) throw new Error(body.detail || "client-keys-failed");
  return body;
}

export default function ClientKeysSection() {
  const { t } = useTranslation();
  const { accessToken, acceptTokens } = useAuth();
  const localNode = useLocalNode();
  const [status, setStatus] = useState<ClientKeysStatus | null>(null);
  const [unavailable, setUnavailable] = useState(false);
  const [loading, setLoading] = useState(true);
  const [mode, setMode] = useState<"rewrap" | "recover">("rewrap");
  const [currentSecret, setCurrentSecret] = useState("");
  const [newSecret, setNewSecret] = useState("");
  const [recoveryKey, setRecoveryKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    if (!accessToken || localNode === false) return;
    let active = true;
    queryClientKeysStatus(accessToken)
      .then((next) => {
        if (!active) return;
        if (next === null) { setUnavailable(true); return; }
        setStatus(next);
        setUnavailable(false);
      })
      .catch(() => { if (active) setError(t("settings.account.client_keys.action_failed")); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [accessToken, localNode, t]);

  if (!accessToken || localNode === false || unavailable) return null;

  const submitAction = async (event: FormEvent) => {
    event.preventDefault();
    if (!accessToken || busy || !status) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      let result: ClientKeysActionResult;
      let successKey: string;
      if (!status.migrated) {
        result = await postClientKeys("/migrate", accessToken, {
          current_password: currentSecret,
          unlock_secret: newSecret,
          recovery_secret: recoveryKey,
        });
        successKey = "settings.account.client_keys.success_migrated";
      } else if (mode === "recover") {
        result = await postClientKeys("/recover", accessToken, {
          recovery_secret: recoveryKey,
          unlock_secret: newSecret,
        });
        successKey = "settings.account.client_keys.success_recovered";
      } else {
        result = await postClientKeys("/rewrap", accessToken, {
          current_unlock_secret: currentSecret,
          unlock_secret: newSecret,
          recovery_secret: recoveryKey,
        });
        successKey = "settings.account.client_keys.success_rewrapped";
      }
      if (result.access_token && result.refresh_token) {
        await acceptTokens(result.access_token, result.refresh_token);
      }
      setCurrentSecret("");
      setNewSecret("");
      setRecoveryKey("");
      setNotice(t(successKey));
      const next = await queryClientKeysStatus(accessToken);
      if (next === null) setUnavailable(true);
      else setStatus(next);
    } catch (cause) {
      setError(
        cause instanceof Error && cause.message !== "client-keys-failed"
          ? cause.message
          : t("settings.account.client_keys.action_failed"),
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className={styles.panel} aria-labelledby="client-keys-heading">
      <h6 id="client-keys-heading">{t("settings.account.client_keys.title")}</h6>
      <p>{t("settings.account.client_keys.description")}</p>
      <p className={styles.status} aria-live="polite">
        {loading
          ? t("settings.account.client_keys.loading")
          : status?.migrated
            ? t("settings.account.client_keys.ready")
            : t("settings.account.client_keys.needs_migration")}
      </p>

      {status && (
        <form onSubmit={(e) => void submitAction(e)}>
          {status.migrated && (
            <div className={`${styles.actions} mb-3`}>
              <SettingsButton
                type="button"
                variant={mode === "rewrap" ? "primary" : "secondary"}
                onClick={() => { setMode("rewrap"); setError(""); setNotice(""); }}
              >
                {t("settings.account.client_keys.rewrap_btn")}
              </SettingsButton>
              <SettingsButton
                type="button"
                variant={mode === "recover" ? "primary" : "secondary"}
                onClick={() => { setMode("recover"); setError(""); setNotice(""); }}
              >
                {t("settings.account.client_keys.recover_btn")}
              </SettingsButton>
            </div>
          )}

          {(!status.migrated || mode === "rewrap") && (
            <div className="mb-2">
              <label className="form-label small" htmlFor="ck-current-secret">
                {t("settings.account.client_keys.current_secret")}
              </label>
              <input
                id="ck-current-secret"
                className="form-control auth-input"
                type="password"
                autoComplete="current-password"
                value={currentSecret}
                onChange={(e) => setCurrentSecret(e.target.value)}
                required
              />
            </div>
          )}

          <div className="mb-2">
            <label className="form-label small" htmlFor="ck-new-secret">
              {t("settings.account.client_keys.new_secret")}
            </label>
            <input
              id="ck-new-secret"
              className="form-control auth-input"
              type="password"
              autoComplete="new-password"
              value={newSecret}
              onChange={(e) => setNewSecret(e.target.value)}
              required
            />
          </div>

          <div className="mb-3">
            <label className="form-label small" htmlFor="ck-recovery-key">
              {t("settings.account.client_keys.recovery_key")}
            </label>
            <input
              id="ck-recovery-key"
              className="form-control auth-input"
              type="password"
              autoComplete="off"
              value={recoveryKey}
              onChange={(e) => setRecoveryKey(e.target.value)}
              required
            />
          </div>

          <SettingsButton type="submit" variant="primary" disabled={busy}>
            {!status.migrated
              ? t("settings.account.client_keys.migrate_btn")
              : mode === "recover"
                ? t("settings.account.client_keys.recover_btn")
                : t("settings.account.client_keys.rewrap_btn")}
          </SettingsButton>
        </form>
      )}

      {error && <p className="alert alert-danger py-2 mt-3" role="alert">{error}</p>}
      {notice && <p className="alert alert-success py-2 mt-3" role="status">{notice}</p>}
    </section>
  );
}
