import { useEffect, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { getCapsizeConfig, type CapsizeConfig } from "../../api/capsize";
import { startCapsizeAuth } from "../../auth/capsizeOidc";
import {
  attachReadonlyNpub, buildSignedTextNote, clearNostrState, connectNip07,
  DEFAULT_NOSTR_RELAYS, getNip07Signer, hasNip07Signer, loadNostrState,
  saveNostrState, type SignedNostrEvent, type StoredNostrState,
} from "../../local_workspace/nostrIdentity";
import { fetchAuthorNotes, publishEventToRelays, validateRelayUrl } from "../../local_workspace/nostrRelay";
import {
  linkNostrToCapsizeSocial, unlinkNostrFromCapsizeSocial, validateSocialOrigin,
} from "../../local_workspace/nostrSocialClient";
import styles from "./LocalChatWorkspace.module.css";
import modalStyles from "./IdentityNostrModal.module.css";

interface Props { onClose: () => void; }

function readToken(): string | null {
  try { return localStorage.getItem("airunner_access_token"); } catch { return null; }
}

function decodeTokenLabel(token: string): string {
  try {
    const part = token.split(".")[1] || "";
    const payload = JSON.parse(atob(part.replace(/-/g, "+").replace(/_/g, "/"))) as Record<string, unknown>;
    return String(payload.preferred_username || payload.email || payload.sub || "Capsize");
  } catch { return "Capsize"; }
}

function shortNpub(npub: string): string {
  return npub.length > 22 ? `${npub.slice(0, 12)}…${npub.slice(-6)}` : npub;
}

export default function IdentityNostrModal({ onClose }: Props) {
  const { t } = useTranslation();
  const [capsizeConfig, setCapsizeConfig] = useState<CapsizeConfig | null>(null);
  const [configLoaded, setConfigLoaded] = useState(false);
  const [capsizeToken, setCapsizeToken] = useState<string | null>(readToken);
  const [nostr, setNostr] = useState<StoredNostrState | null>(loadNostrState);
  const [readonlyInput, setReadonlyInput] = useState("");
  const [relayText, setRelayText] = useState(() => (loadNostrState()?.relays ?? DEFAULT_NOSTR_RELAYS).join("\n"));
  const [socialOrigin, setSocialOrigin] = useState(() => loadNostrState()?.socialOrigin ?? "");
  const [noteText, setNoteText] = useState("");
  const [notes, setNotes] = useState<SignedNostrEvent[]>([]);
  const [feedLoaded, setFeedLoaded] = useState(false);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  useEffect(() => {
    let active = true;
    getCapsizeConfig()
      .then((cfg) => { if (active) setCapsizeConfig(cfg); })
      .catch(() => { if (active) setCapsizeConfig(null); })
      .finally(() => { if (active) setConfigLoaded(true); });
    return () => { active = false; };
  }, []);
  const parseRelays = (): string[] => {
    const lines = relayText.split("\n").map((s) => s.trim()).filter(Boolean);
    if (lines.length === 0) throw new Error(t("localChat.identity.nostr_err_invalid_relay"));
    return lines.map(validateRelayUrl);
  };
  const runBusy = async (fn: () => Promise<void>, fallbackErr: string) => {
    setBusy(true); setError(""); setNotice("");
    try { await fn(); } catch (err) {
      setError(err instanceof Error ? err.message : fallbackErr);
    } finally { setBusy(false); }
  };
  const handleDisconnectCapsize = () => {
    try {
      localStorage.removeItem("airunner_access_token");
      localStorage.removeItem("airunner_refresh_token");
    } catch { /* ignore */ }
    setCapsizeToken(null);
  };
  const handleConnectNip07 = () => {
    if (!hasNip07Signer()) { setError(t("localChat.identity.nostr_nip07_missing")); return; }
    void runBusy(async () => {
      const profile = await connectNip07();
      setNostr(saveNostrState({ ...profile, relays: parseRelays(), socialOrigin: socialOrigin.trim() }));
    }, t("localChat.identity.nostr_err_invalid_key"));
  };
  const handleAttachReadonly = (e: FormEvent) => {
    e.preventDefault(); setError(""); setNotice("");
    try {
      const profile = attachReadonlyNpub(readonlyInput);
      setNostr(saveNostrState({ ...profile, relays: parseRelays(), socialOrigin: socialOrigin.trim() }));
      setReadonlyInput("");
    } catch { setError(t("localChat.identity.nostr_err_invalid_key")); }
  };

  const handleSaveRelays = () => {
    if (!nostr) return;
    setError(""); setNotice("");
    try {
      const saved = saveNostrState({ ...nostr, relays: parseRelays(), socialOrigin: socialOrigin.trim() });
      setNostr(saved); setRelayText(saved.relays.join("\n"));
    } catch { setError(t("localChat.identity.nostr_err_invalid_relay")); }
  };

  const handleSocialLink = (unlink: boolean) => {
    if (!nostr) return;
    if (!capsizeToken) { setError(t("localChat.identity.capsize_not_connected")); return; }
    if (!unlink && (nostr.mode !== "nip07" || !hasNip07Signer())) {
      setError(t("localChat.identity.nostr_err_needs_signer")); return;
    }
    void runBusy(async () => {
      const cleanOrigin = validateSocialOrigin(socialOrigin);
      if (unlink) {
        await unlinkNostrFromCapsizeSocial({ socialOrigin: cleanOrigin, accessToken: capsizeToken });
        setNotice(t("localChat.identity.nostr_social_unlinked"));
      } else {
        await linkNostrToCapsizeSocial({ socialOrigin: cleanOrigin, accessToken: capsizeToken, signer: getNip07Signer() });
        setNostr(saveNostrState({ ...nostr, socialOrigin: cleanOrigin }));
        setNotice(t("localChat.identity.nostr_social_linked"));
      }
    }, "Social link failed.");
  };

  const handlePublishNote = (e: FormEvent) => {
    e.preventDefault();
    if (!nostr) return;
    if (nostr.mode !== "nip07" || !hasNip07Signer()) {
      setError(t("localChat.identity.nostr_err_needs_signer")); return;
    }
    void runBusy(async () => {
      const signed = await buildSignedTextNote(noteText, [], getNip07Signer());
      const results = await publishEventToRelays(parseRelays(), signed);
      setNoteText("");
      setNotice(t("localChat.identity.nostr_published_ok", { count: results.filter((r) => r.ok).length }));
    }, "Publish failed.");
  };

  const handleLoadFeed = () => {
    if (!nostr) return;
    void runBusy(async () => {
      setNotes(await fetchAuthorNotes(parseRelays(), nostr.pubkey, 20));
      setFeedLoaded(true);
    }, "Feed load failed.");
  };

  return (
    <div className={styles.modalBackdrop} role="dialog" aria-modal="true" aria-label={t("localChat.identity.title")} onClick={onClose}>
      <div className={styles.modalCard} onClick={(e) => e.stopPropagation()}>
        <h2 className={styles.modalTitle}>{t("localChat.identity.title")}</h2>
        <p className={styles.modalDesc}>{t("localChat.identity.subtitle")}</p>
        <section className={styles.syncSection}>
          <strong className={styles.syncHeading}>{t("localChat.identity.capsize_heading")}</strong>
          <p className={styles.syncCounts}>{t("localChat.identity.capsize_desc")}</p>
          {capsizeToken ? (
            <div className={styles.syncGrid}>
              <span className={styles.chip}>{t("localChat.identity.capsize_connected", { label: decodeTokenLabel(capsizeToken) })}</span>
              <button type="button" className={styles.ghostBtn} onClick={handleDisconnectCapsize}>{t("localChat.identity.capsize_disconnect_btn")}</button>
            </div>
          ) : configLoaded && !capsizeConfig?.enabled ? (
            <p className={styles.syncCounts}>{t("localChat.identity.capsize_unavailable")}</p>
          ) : (
            <div className={styles.syncGrid}>
              <span className={styles.syncCounts}>{t("localChat.identity.capsize_not_connected")}</span>
              <button type="button" className={styles.sendBtn} disabled={busy || !configLoaded} onClick={() => void runBusy(() => startCapsizeAuth("login", { returnTo: "/chat" }), t("localChat.identity.capsize_unavailable"))}>{t("localChat.identity.capsize_signin_btn")}</button>
            </div>
          )}
        </section>
        <section className={`${styles.syncSection} ${modalStyles.sectionSpaced}`}>
          <strong className={styles.syncHeading}>{t("localChat.identity.nostr_heading")}</strong>
          <p className={styles.syncCounts}>{t("localChat.identity.nostr_desc")}</p>
          {!nostr ? (
            <>
              <div className={styles.syncGrid}>
                <button type="button" className={styles.sendBtn} disabled={busy} onClick={handleConnectNip07}>{t("localChat.identity.nostr_connect_nip07")}</button>
              </div>
              <form className={`${styles.field} ${modalStyles.fieldSpaced}`} onSubmit={handleAttachReadonly}>
                <span>{t("localChat.identity.nostr_readonly_label")}</span>
                <div className={styles.syncGrid}>
                  <input className={`${styles.input} ${modalStyles.flexInput}`} value={readonlyInput} placeholder={t("localChat.identity.nostr_readonly_placeholder")} onChange={(e) => setReadonlyInput(e.target.value)} />
                  <button type="submit" className={styles.ghostBtn}>{t("localChat.identity.nostr_attach_btn")}</button>
                </div>
              </form>
            </>
          ) : (
            <>
              <div className={styles.syncGrid}>
                <span className={styles.chip}>
                  {t(nostr.mode === "nip07" ? "localChat.identity.nostr_connected_nip07" : "localChat.identity.nostr_connected_readonly")} · {shortNpub(nostr.npub)}
                </span>
                <button type="button" className={`${styles.ghostBtn} ${styles.dangerBtn}`} onClick={() => { clearNostrState(); setNostr(null); setNotes([]); setFeedLoaded(false); }}>
                  {t("localChat.identity.nostr_disconnect_btn")}
                </button>
              </div>
              <label className={`${styles.field} ${modalStyles.fieldSpaced}`}>
                <span>{t("localChat.identity.nostr_relays_label")}</span>
                <textarea className={styles.input} rows={2} value={relayText} onChange={(e) => setRelayText(e.target.value)} />
                <button type="button" className={`${styles.ghostBtn} ${modalStyles.selfStart}`} onClick={handleSaveRelays}>{t("localChat.identity.nostr_save_relays")}</button>
              </label>
              <label className={styles.field}>
                <span>{t("localChat.identity.nostr_social_origin_label")}</span>
                <input className={styles.input} value={socialOrigin} placeholder={t("localChat.identity.nostr_social_origin_placeholder")} onChange={(e) => setSocialOrigin(e.target.value)} />
                <div className={styles.syncGrid}>
                  <button type="button" className={styles.ghostBtn} disabled={busy} onClick={() => handleSocialLink(false)}>{t("localChat.identity.nostr_link_social_btn")}</button>
                  <button type="button" className={styles.ghostBtn} disabled={busy} onClick={() => handleSocialLink(true)}>{t("localChat.identity.nostr_unlink_social_btn")}</button>
                </div>
              </label>
              <form className={styles.field} onSubmit={handlePublishNote}>
                <span>{t("localChat.identity.nostr_post_heading")}</span>
                <textarea className={styles.input} rows={2} value={noteText} placeholder={t("localChat.identity.nostr_post_placeholder")} onChange={(e) => setNoteText(e.target.value)} />
                <div className={styles.syncGrid}>
                  <button type="submit" className={styles.sendBtn} disabled={busy}>{t("localChat.identity.nostr_publish_btn")}</button>
                  <button type="button" className={styles.ghostBtn} disabled={busy} onClick={handleLoadFeed}>{t("localChat.identity.nostr_feed_btn")}</button>
                </div>
              </form>
              {feedLoaded && (
                notes.length === 0 ? <p className={styles.syncCounts}>{t("localChat.identity.nostr_feed_empty")}</p> : (
                  <ul className={styles.syncList}>
                    {notes.map((ev) => (
                      <li key={ev.id} className={styles.syncPanel}>
                        <div className={styles.syncCounts}>{new Date(ev.created_at * 1000).toLocaleString()}</div>
                        <div>{ev.content}</div>
                      </li>
                    ))}
                  </ul>
                )
              )}
            </>
          )}
        </section>
        {error && <p role="alert" className={`${styles.syncError} ${modalStyles.errorText}`}>{error}</p>}
        {notice && <p role="status" className={modalStyles.noticeText}>{notice}</p>}
        <div className={styles.modalFooter}>
          <button type="button" className={styles.ghostBtn} onClick={onClose}>{t("localChat.identity.close_btn")}</button>
        </div>
      </div>
    </div>
  );
}
