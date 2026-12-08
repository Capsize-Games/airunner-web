import { useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { useVoice } from "../../hooks/useVoice";
import { cancelArtJob, fetchArtResult, pollArtJob, startArtJob } from "../../local_workspace/artClient";
import { revokeAllObjectUrls, revokeObjectUrl, validateAttachmentFile } from "../../local_workspace/attachments";
import { detectCrisisTheme } from "../../local_workspace/crisisDetector";
import { streamDirectChat } from "../../local_workspace/directChatClient";
import { loadDraft, loadPersona, personaPromptBlock, saveDraft, savePersona } from "../../local_workspace/persona";
import { formatGapLabel, isTimeGap } from "../../local_workspace/timeDividers";
import type { LocalCharacter, LocalMessage, MessagePart } from "../../local_workspace/types";
import { useLocalWorkspace } from "../../hooks/useLocalWorkspace";
import ConfirmModal from "./ConfirmModal";
import ConsentGateModal from "./ConsentGateModal";
import LocalChatBanners from "./LocalChatBanners";
import LocalChatComposer from "./LocalChatComposer";
import LocalChatHeader from "./LocalChatHeader";
import styles from "./LocalChatWorkspace.module.css";
import LocalMessageBubble from "./LocalMessageBubble";
import CharacterModal from "./CharacterModal";
import LocalSidebar from "./LocalSidebar";
import ProviderSetupModal from "./ProviderSetupModal";

interface Pending {
  id: string;
  name: string;
  mime: string;
  url: string;
  blob: Blob;
}

export default function LocalChatWorkspace() {
  const { t, i18n } = useTranslation();
  const ws = useLocalWorkspace();
  const char = ws.activeCharacter;
  const [streaming, setStreaming] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [showProvider, setShowProvider] = useState(false);
  const [charModal, setCharModal] = useState<{ open: boolean; editing: LocalCharacter | null }>({ open: false, editing: null });
  const [statusNote, setStatusNote] = useState("");
  const [crisisVisible, setCrisisVisible] = useState(false);
  const [confirm, setConfirm] = useState<null | "wipe" | "clear">(null);
  const [showPersona, setShowPersona] = useState(false);
  const [theme, setTheme] = useState(() => { try { return window.localStorage.getItem("uwuchat_local_theme") ?? "dark"; } catch { return "dark"; } });
  const [persona, setPersonaState] = useState(loadPersona);
  const [pending, setPending] = useState<Pending[]>([]);
  const [attachWarn, setAttachWarn] = useState("");
  const [imageBusy, setImageBusy] = useState("");
  const [atBottom, setAtBottom] = useState(true);
  const [autoRead, setAutoRead] = useState(false);
  const [draft, setDraftState] = useState(() => (char ? loadDraft(char.id) : ""));
  const abortRef = useRef<AbortController | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const activeId = char?.id ?? "";
  const voice = useVoice({ providerKind: ws.provider.kind, engineOrigin: ws.provider.baseUrl, token: ws.provider.apiKey, voiceId: char?.voiceId, autoRead });

  const providerReady = ws.provider.kind !== "openrouter" || Boolean(ws.provider.apiKey.trim());
  const visionCapable = ws.provider.kind !== "airunner";
  const attachmentUrls = useMemo(() => Object.fromEntries(pending.map((p) => [p.id, p.url])), [pending]);
  const personaBlock = useMemo(() => personaPromptBlock(persona), [persona]);

  useEffect(() => { setDraftState(char ? loadDraft(char.id) : ""); setPending([]); }, [activeId]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => () => { abortRef.current?.abort(); revokeAllObjectUrls(); }, []);
  useEffect(() => {
    const el = scrollRef.current;
    if (atBottom && el) el.scrollTop = el.scrollHeight;
  }, [ws.activeMessages, streaming, atBottom]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { try { window.localStorage.setItem("uwuchat_local_theme", theme); } catch { /* ignore */ } }, [theme]);

  const setDraft = (v: string) => { setDraftState(v); if (char) saveDraft(char.id, v); };
  const scrollToLatest = () => {
    if (scrollRef.current) scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    setAtBottom(true);
  };

  const runGeneration = async (history: LocalMessage[]) => {
    if (!char) return;
    const replyId = `bot-${Date.now()}`;
    const controller = new AbortController();
    abortRef.current = controller;
    setStreaming(true);
    ws.setThreadMessages(char.id, (prev) => [...prev, { id: replyId, role: "assistant", content: "", createdAt: new Date().toISOString() }]);
    try {
      let reasoning = "";
      const full = await streamDirectChat({
        config: ws.provider, character: char, history, signal: controller.signal,
        personaBlock: personaBlock || undefined,
        visionCapable,
        onToken: (acc) => { ws.setThreadMessages(char.id, (prev) => prev.map((m) => (m.id === replyId ? { ...m, content: acc } : m))); },
        onReasoning: (acc) => { reasoning = acc; ws.setThreadMessages(char.id, (prev) => prev.map((m) => (m.id === replyId ? { ...m, reasoning: acc } : m))); },
      });
      void full;
      if (controller.signal.aborted && !reasoning) {
        ws.setThreadMessages(char.id, (prev) => prev.filter((m) => m.id !== replyId || Boolean(m.content.trim())));
        return;
      }
      const saved = await readReply(replyId, char.id);
      if (saved && detectCrisisTheme(`${saved.content} ${saved.reasoning ?? ""}`)) setCrisisVisible(true);
      if (saved && autoRead && saved.content.trim()) void voice.speak(saved.content);
    } catch (err) {
      if (controller.signal.aborted) return;
      const text = err instanceof Error ? err.message : t("localChat.banners.request_failed");
      ws.setThreadMessages(char.id, (prev) => prev.map((m) => (m.id === replyId ? { ...m, content: text, error: true } : m)));
    } finally { abortRef.current = null; setStreaming(false); }
  };

  const readReply = async (replyId: string, charId: string): Promise<LocalMessage | null> => {
    let found: LocalMessage | null = null;
    ws.setThreadMessages(charId, (prev) => { found = prev.find((m) => m.id === replyId) ?? null; return prev; });
    return found;
  };

  const handleSend = async () => {
    const text = draft.trim();
    if ((!text && pending.length === 0) || streaming || !char) return;
    voice.stop();
    if (pending.length > 0 && !visionCapable) setAttachWarn(t("localChat.attach.non_vision_warn"));
    if (detectCrisisTheme(text)) setCrisisVisible(true);
    const parts: MessagePart[] = pending.map((p) => (p.mime.startsWith("image/") ? { kind: "image", blobId: p.id, mime: p.mime, name: p.name } : { kind: "file", blobId: p.id, name: p.name, mime: p.mime }));
    const userMsg: LocalMessage = { id: `usr-${Date.now()}`, role: "user", content: text || pending.map((p) => p.name).join(", "), createdAt: new Date().toISOString(), ...(parts.length ? { parts } : {}) };
    const nextHistory = [...ws.activeMessages, userMsg];
    setDraft("");
    saveDraft(char.id, "");
    for (const p of pending) revokeObjectUrl(p.id);
    setPending([]);
    ws.setThreadMessages(char.id, () => nextHistory);
    await runGeneration(nextHistory);
  };

  const handleFiles = async (files: FileList | File[]) => {
    setAttachWarn("");
    for (const file of [...files] as File[]) {
      try {
        const valid = await validateAttachmentFile(file as Blob & { name: string }, pending.length);
        const url = URL.createObjectURL(valid.blob);
        setPending((prev) => [...prev, { id: valid.blobId, name: valid.name, mime: valid.mime, url, blob: valid.blob }]);
      } catch (err) {
        setAttachWarn(err instanceof Error ? err.message : t("localChat.attach.rejected"));
        break;
      }
    }
  };

  const handleMic = () => {
    if (voice.state !== "idle") { voice.stop(); return; }
    if (ws.provider.kind === "airunner") {
      void captureAndTranscribe();
      return;
    }
    voice.listenOnce((text) => setDraft([draft, text].filter(Boolean).join(" ")));
  };

  const captureAndTranscribe = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const rec = new MediaRecorder(stream);
      const chunks: Blob[] = [];
      rec.ondataavailable = (e) => { if (e.data.size) chunks.push(e.data); };
      rec.onstop = async () => {
        stream.getTracks().forEach((tr) => tr.stop());
        const blob = new Blob(chunks, { type: rec.mimeType || "audio/webm" });
        try {
          const text = await voice.transcribeBlob(blob);
          if (text) setDraft([draft, text].filter(Boolean).join(" "));
          else setAttachWarn(t("localChat.voice.empty_transcript"));
        } catch { setAttachWarn(t("localChat.voice.stt_failed")); }
      };
      rec.start();
      setTimeout(() => { if (rec.state !== "inactive") rec.stop(); }, 15000);
    } catch { setAttachWarn(t("localChat.voice.mic_denied")); }
  };

  const handleGenerateImage = async () => {
    if (!char || imageBusy) return;
    const prompt = draft.trim() || t("localChat.art.default_prompt");
    if (ws.provider.kind !== "airunner") { setAttachWarn(t("localChat.art.airunner_only")); return; }
    const ctl = new AbortController();
    abortRef.current = ctl;
    setImageBusy(prompt);
    try {
      const jobId = await startArtJob(ws.provider.baseUrl, ws.provider.apiKey, prompt, "zimage");
      await pollArtJob(ws.provider.baseUrl, ws.provider.apiKey, jobId, ctl.signal);
      const blob = await fetchArtResult(ws.provider.baseUrl, ws.provider.apiKey, jobId);
      const url = URL.createObjectURL(blob);
      const blobId = `art-${Date.now()}`;
      setPending((prev) => [...prev, { id: blobId, name: "generated.png", mime: "image/png", url, blob }]);
      setStatusNote(t("localChat.art.ready_note"));
    } catch (err) {
      if (ctl.signal.aborted) {
        try { await cancelArtJob(ws.provider.baseUrl, ws.provider.apiKey, imageBusy); } catch { /* ignore */ }
      }
      setAttachWarn(err instanceof Error ? err.message : t("localChat.art.failed"));
    } finally { setImageBusy(""); abortRef.current = null; }
  };

  const doWipe = () => { abortRef.current?.abort(); voice.stop(); ws.wipeAllData(); setConfirm(null); setStatusNote(t("localChat.banners.wiped_note")); };
  const doClear = () => { if (char) ws.clearThread(char); setConfirm(null); };

  return (
    <div className={`${styles.shell} ${theme === "light" ? styles.themeLight : ""}`}>
      <LocalSidebar open={sidebarOpen} onCloseMobile={() => setSidebarOpen(false)} characters={ws.characters} threads={ws.threads} activeId={char?.id ?? ""} provider={ws.provider} providerReady={providerReady} onSelect={(id) => { abortRef.current?.abort(); voice.stop(); ws.setActiveId(id); }} onNewCharacter={() => setCharModal({ open: true, editing: null })} onOpenProvider={() => setShowProvider(true)} onExport={() => { const blob = new Blob([ws.exportJson(false)], { type: "application/json" }); const url = URL.createObjectURL(blob); const a = document.createElement("a"); a.href = url; a.download = "uwuchat-local-backup.json"; a.click(); URL.revokeObjectURL(url); setStatusNote(t("localChat.banners.exported_note")); }} onImportText={(raw) => { try { setStatusNote(ws.importWorkspaceJson(raw)); } catch (err) { setStatusNote(err instanceof Error ? err.message : t("localChat.banners.import_error")); } }} onWipe={() => setConfirm("wipe")} />
      <main className={styles.main}>
        <LocalChatHeader character={char} onOpenMobileSidebar={() => setSidebarOpen(true)} onEditCharacter={() => setCharModal({ open: true, editing: char })} onClearThread={() => setConfirm("clear")} onOpenProvider={() => setShowProvider(true)} />
        <div style={{ display: "flex", gap: 8, padding: "8px 20px 0" }}>
          <button type="button" className={styles.ghostBtn} onClick={() => setShowPersona(true)}>{t("localChat.ux.persona_btn")}</button>
          <button type="button" className={styles.ghostBtn} onClick={() => setTheme((v) => (v === "dark" ? "light" : "dark"))}>{t("localChat.ux.theme_btn")}</button>
          <button type="button" className={styles.ghostBtn} aria-pressed={autoRead} onClick={() => setAutoRead((v) => !v)}>{t("localChat.voice.auto_read")}</button>
        </div>
        <LocalChatBanners providerReady={providerReady} crisisVisible={crisisVisible} statusNote={statusNote || attachWarn || voice.lastError || imageBusy} onOpenProvider={() => setShowProvider(true)} onDismissCrisis={() => setCrisisVisible(false)} onClearStatus={() => { setStatusNote(""); setAttachWarn(""); voice.clearError(); }} />
        <section ref={scrollRef} className={styles.messages} aria-label="Conversation" onScroll={(e) => { const el = e.currentTarget; setAtBottom(el.scrollHeight - el.scrollTop - el.clientHeight < 40); }}>
          {ws.activeMessages.map((msg, idx) => {
            const prev = ws.activeMessages[idx - 1];
            const gap = prev && isTimeGap(prev.createdAt, msg.createdAt);
            return (
              <div key={msg.id}>
                {gap && <div className={styles.gapDivider}>{formatGapLabel(msg.createdAt, i18n.language)}</div>}
                <LocalMessageBubble message={msg} character={char} attachmentUrls={attachmentUrls} onSpeak={(text) => void voice.speak(text)} speaking={voice.state === "speaking"} />
              </div>
            );
          })}
        </section>
        {!atBottom && (
          <div className={styles.jumpPill}>
            <button type="button" className={styles.ghostBtn} onClick={scrollToLatest}>{t("localChat.ux.jump_latest")}</button>
          </div>
        )}
        <LocalChatComposer characterName={char.name} modelLabel={ws.provider.model} draft={draft} setDraft={setDraft} streaming={streaming} onSend={() => void handleSend()} onStop={() => { abortRef.current?.abort(); voice.stop(); }} onRetry={() => { const trimmed = [...ws.activeMessages]; if (trimmed[trimmed.length - 1]?.role === "assistant") trimmed.pop(); if (trimmed.some((m) => m.role === "user")) { ws.setThreadMessages(char.id, () => trimmed); void runGeneration(trimmed); } }} onOpenProvider={() => setShowProvider(true)} pending={pending} onPickFiles={(f) => void handleFiles(f)} onRemovePending={(id) => { revokeObjectUrl(id); setPending((prev) => prev.filter((p) => p.id !== id)); }} onPasteFiles={(f) => void handleFiles(f)} micOn={voice.state === "listening"} browserVoice={ws.provider.kind !== "airunner"} onMicToggle={handleMic} voiceLabel={voice.state === "listening" ? t("localChat.voice.stop_btn") : t("localChat.voice.mic_btn")} onGenerateImage={() => void handleGenerateImage()} imageBusy={Boolean(imageBusy)} />
      </main>
      {!ws.consent.accepted && <ConsentGateModal onAccept={ws.acceptConsent} />}
      {showProvider && <ProviderSetupModal config={ws.provider} onSave={ws.saveProvider} onClose={() => setShowProvider(false)} />}
      {showPersona && (
        <div className={styles.modalBackdrop} role="presentation" onClick={() => setShowPersona(false)}>
          <div className={styles.modalCard} role="dialog" aria-modal="true" aria-label={t("localChat.ux.persona_title")} onClick={(e) => e.stopPropagation()}>
            <h2 className={styles.modalTitle}>{t("localChat.ux.persona_title")}</h2>
            <p className={styles.modalDesc}>{t("localChat.ux.persona_desc")}</p>
            <label className={styles.field}>{t("localChat.ux.persona_name")}<input className={styles.input} value={persona.displayName} onChange={(e) => setPersonaState({ ...persona, displayName: e.target.value })} /></label>
            <label className={styles.field}>{t("localChat.ux.persona_pronouns")}<input className={styles.input} value={persona.pronouns} onChange={(e) => setPersonaState({ ...persona, pronouns: e.target.value })} /></label>
            <label className={styles.field}>{t("localChat.ux.persona_note")}<input className={styles.input} value={persona.note} onChange={(e) => setPersonaState({ ...persona, note: e.target.value })} /></label>
            <div className={styles.modalFooter}>
              <button type="button" className={styles.ghostBtn} onClick={() => setShowPersona(false)}>{t("common.cancel")}</button>
              <button type="button" className={styles.sendBtn} onClick={() => { savePersona(persona); setShowPersona(false); }}>{t("common.save")}</button>
            </div>
          </div>
        </div>
      )}
      {charModal.open && <CharacterModal editing={charModal.editing} onClose={() => setCharModal({ open: false, editing: null })} onSave={(data) => { if (charModal.editing) ws.updateCharacter({ ...charModal.editing, ...data }); else ws.createCharacter(data); setCharModal({ open: false, editing: null }); }} onDelete={charModal.editing ? (id) => { ws.deleteCharacter(id); setCharModal({ open: false, editing: null }); } : undefined} />}
      {confirm === "wipe" && <ConfirmModal title={t("localChat.ux.wipe_title")} body={t("localChat.banners.wipe_confirm")} confirmLabel={t("localChat.sidebar.wipe_btn")} onConfirm={doWipe} onCancel={() => setConfirm(null)} />}
      {confirm === "clear" && <ConfirmModal title={t("localChat.ux.clear_title")} body={t("localChat.ux.clear_body")} confirmLabel={t("localChat.header.clear_btn")} onConfirm={doClear} onCancel={() => setConfirm(null)} />}
    </div>
  );
}
