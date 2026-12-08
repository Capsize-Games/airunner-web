import { useState } from "react";
import { useTranslation } from "react-i18next";
import type { PairedDevice } from "../../local_workspace/pairing";
import styles from "./LocalChatWorkspace.module.css";

interface Props {
  nodeOrigin: string;
  onOriginChange: (origin: string) => void;
  devices: PairedDevice[];
  hasPairedNode: boolean;
  busy: boolean;
  onPair: (code: string) => Promise<void>;
  onPush: () => Promise<void>;
  onPull: () => Promise<void>;
  onRevoke: (id: string) => void;
  onError: (msg: string) => void;
}

export default function LocalSyncPairingBox(props: Props) {
  const { t } = useTranslation();
  const [code, setCode] = useState("");

  const handlePair = async () => {
    try {
      await props.onPair(code);
      setCode("");
    } catch (err) {
      props.onError(err instanceof Error ? err.message : "Pairing failed.");
    }
  };

  const handlePush = async () => {
    try {
      await props.onPush();
    } catch (err) {
      props.onError(err instanceof Error ? err.message : "Push failed.");
    }
  };

  const handlePull = async () => {
    try {
      await props.onPull();
    } catch (err) {
      props.onError(err instanceof Error ? err.message : "Pull failed.");
    }
  };

  return (
    <div className={styles.syncSection}>
      <strong className={styles.syncHeading}>
        {t("localChat.sync.pair_title")}
      </strong>
      <div className={styles.syncGrid}>
        <input
          type="url"
          className={styles.input}
          aria-label="Local node URL"
          value={props.nodeOrigin}
          onChange={(e) => props.onOriginChange(e.target.value)}
        />
        <input
          type="text"
          className={styles.input}
          aria-label={t("localChat.sync.pair_code_label")}
          placeholder={t("localChat.sync.pair_code_label")}
          value={code}
          onChange={(e) => setCode(e.target.value)}
        />
        <button
          type="button"
          className={styles.ghostBtn}
          disabled={props.busy || !code.trim()}
          onClick={() => void handlePair()}
        >
          {t("localChat.sync.pair_btn")}
        </button>
        {props.hasPairedNode && (
          <>
            <button
              type="button"
              className={styles.ghostBtn}
              disabled={props.busy}
              onClick={() => void handlePush()}
            >
              Push
            </button>
            <button
              type="button"
              className={styles.ghostBtn}
              disabled={props.busy}
              onClick={() => void handlePull()}
            >
              Pull
            </button>
          </>
        )}
      </div>
      {props.devices.length > 0 && (
        <ul className={styles.syncList}>
          {props.devices.map((d) => (
            <li key={d.id} className={styles.syncConflictRow}>
              <span>
                {d.label} ({d.id}){d.revoked ? " [revoked]" : ""}
              </span>
              {!d.revoked && (
                <button
                  type="button"
                  className={`${styles.ghostBtn} ${styles.dangerBtn}`}
                  onClick={() => props.onRevoke(d.id)}
                >
                  {t("localChat.sync.revoke_btn")}
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
