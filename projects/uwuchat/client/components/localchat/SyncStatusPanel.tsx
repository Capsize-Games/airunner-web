import { useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import type { SyncConflictItem } from "../../hooks/syncPanelHelpers";
import type { PairedDevice } from "../../local_workspace/pairing";
import styles from "./LocalChatWorkspace.module.css";
import LocalSyncConflictList from "./LocalSyncConflictList";
import LocalSyncPairingBox from "./LocalSyncPairingBox";

interface Props {
  lastSyncedAt: string;
  pendingCount: number;
  conflictCount: number;
  enabled: boolean;
  busy?: boolean;
  conflicts?: SyncConflictItem[];
  onEnable?: () => void;
  onExportEncrypted?: (passphrase: string) => Promise<string>;
  onImportMerge?: (raw: string, passphrase: string) => Promise<void>;
  onResolveConflict?: (characterId: string, choice: "mine" | "theirs") => void;
  onExportCharacter?: () => string | null;
  nodeOrigin?: string;
  onNodeOriginChange?: (origin: string) => void;
  devices?: PairedDevice[];
  hasPairedNode?: boolean;
  onPairNode?: (code: string) => Promise<void>;
  onPushNode?: (passphrase: string) => Promise<void>;
  onPullNode?: (passphrase: string) => Promise<void>;
  onRevokeDevice?: (id: string) => void;
}

function downloadJson(filename: string, text: string): void {
  const blob = new Blob([text], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export default function SyncStatusPanel(props: Props) {
  const { t } = useTranslation();
  const [expanded, setExpanded] = useState(false);
  const [passphrase, setPassphrase] = useState("");
  const [error, setError] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);

  const handleExportEncrypted = async () => {
    if (!props.onExportEncrypted) return;
    setError("");
    try {
      const env = await props.onExportEncrypted(passphrase);
      downloadJson("uwuchat-sync-v2.json", env);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Export failed.");
    }
  };

  const handleImportFile = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file || !props.onImportMerge) return;
    setError("");
    file
      .text()
      .then((raw) => props.onImportMerge?.(raw, passphrase))
      .catch((err) => {
        setError(err instanceof Error ? err.message : t("localChat.banners.import_error"));
      });
  };

  const showDetails = props.enabled && (expanded || (props.conflicts?.length ?? 0) > 0);

  return (
    <section className={styles.syncPanel} aria-label={t("localChat.sync.status_label")}>
      <div className={styles.syncTop}>
        <div className={styles.syncMeta}>
          <span role="status">
            {props.enabled
              ? t("localChat.sync.last_synced", {
                  when: props.lastSyncedAt || t("localChat.sync.never"),
                })
              : t("localChat.sync.opt_in_hint")}
          </span>
          <span className={styles.syncCounts}>
            {t("localChat.sync.pending", { count: props.pendingCount })} ·{" "}
            {t("localChat.sync.conflicts", { count: props.conflictCount })}
          </span>
        </div>
        <div className={styles.syncRowActions}>
          {!props.enabled && props.onEnable && (
            <button type="button" className={styles.ghostBtn} onClick={props.onEnable}>
              {t("localChat.sync.enable_btn")}
            </button>
          )}
          {props.enabled && (
            <button
              type="button"
              className={styles.ghostBtn}
              aria-expanded={showDetails}
              onClick={() => setExpanded((v) => !v)}
            >
              {t("localChat.sync.status_label")}
            </button>
          )}
        </div>
      </div>

      {showDetails && (
        <div className={styles.syncBody}>
          <div className={styles.syncGrid}>
            <input
              type="password"
              className={styles.input}
              aria-label={t("localChat.sync.passphrase_label")}
              placeholder={t("localChat.sync.passphrase_label")}
              value={passphrase}
              onChange={(e) => setPassphrase(e.target.value)}
            />
            {props.onExportEncrypted && (
              <button
                type="button"
                className={styles.ghostBtn}
                disabled={props.busy}
                onClick={() => void handleExportEncrypted()}
              >
                {t("localChat.sync.export_encrypted_btn")}
              </button>
            )}
            {props.onImportMerge && (
              <>
                <button
                  type="button"
                  className={styles.ghostBtn}
                  disabled={props.busy}
                  onClick={() => fileRef.current?.click()}
                >
                  {t("localChat.sync.import_merge_btn")}
                </button>
                <input
                  ref={fileRef}
                  type="file"
                  accept="application/json"
                  style={{ display: "none" }}
                  onChange={handleImportFile}
                />
              </>
            )}
            {props.onExportCharacter && (
              <button
                type="button"
                className={styles.ghostBtn}
                onClick={() => {
                  const json = props.onExportCharacter?.();
                  if (json) downloadJson("character.uwuchat.json", json);
                }}
              >
                uwuchat.character
              </button>
            )}
          </div>

          {error && (
            <p className={styles.syncError} role="alert">
              {error}
            </p>
          )}

          {props.conflicts && props.onResolveConflict && (
            <LocalSyncConflictList
              conflicts={props.conflicts}
              onResolve={props.onResolveConflict}
            />
          )}

          {props.onPairNode && props.onNodeOriginChange && (
            <LocalSyncPairingBox
              nodeOrigin={props.nodeOrigin ?? ""}
              onOriginChange={props.onNodeOriginChange}
              devices={props.devices ?? []}
              hasPairedNode={Boolean(props.hasPairedNode)}
              busy={Boolean(props.busy)}
              onPair={props.onPairNode}
              onPush={() => props.onPushNode?.(passphrase) ?? Promise.resolve()}
              onPull={() => props.onPullNode?.(passphrase) ?? Promise.resolve()}
              onRevoke={(id) => props.onRevokeDevice?.(id)}
              onError={setError}
            />
          )}
        </div>
      )}
    </section>
  );
}
