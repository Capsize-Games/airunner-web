import "../../i18n";
import { useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { useLocalWorkspace } from "../../hooks/useLocalWorkspace";
import { useLocalChatSession } from "../../hooks/useLocalChatSession";
import { useThreadSearch } from "../../hooks/useThreadSearch";
import { useVoice } from "../../hooks/useVoice";
import {
  cancelArtJob,
  fetchArtResult,
  pollArtJob,
  startArtJob,
} from "../../local_workspace/artClient";
import {
  blobToDataUrl,
  revokeAllObjectUrls,
  revokeObjectUrl,
  validateAttachmentFile,
} from "../../local_workspace/attachments";
import { detectCrisisTheme } from "../../local_workspace/crisisDetector";
import type { VisionImageInput } from "../../local_workspace/directChatClient";
import { addFact, deleteFact, listFacts } from "../../local_workspace/memory";
import { parseSlashInput } from "../../local_workspace/tools";
import { runSlashCommand } from "../../local_workspace/toolBroker";
import type { CharacterLike } from "../../local_workspace/tools";
import { copyTextToClipboard } from "../../local_workspace/messageOps";
import {
  loadDraft,
  loadPersona,
  personaPromptBlock,
  saveDraft,
  savePersona,
} from "../../local_workspace/persona";
import { messageText, textMessage } from "../../local_workspace/types";
import type {
  LocalCharacter,
  LocalMessage,
  MessagePart,
  UserPersona,
} from "../../local_workspace/types";
import { uuidv4 } from "../../local_workspace/uuid";
import ConfirmModal from "./ConfirmModal";
import LocalChatBanners from "./LocalChatBanners";
import LocalChatComposer from "./LocalChatComposer";
import LocalChatHeader from "./LocalChatHeader";
import LocalChatOverlays from "./LocalChatOverlays";
import styles from "./LocalChatWorkspace.module.css";
import LocalSidebar from "./LocalSidebar";
import SlashSuggest from "./SlashSuggest";
import SyncStatusPanel from "./SyncStatusPanel";
import LocalThreadView from "./LocalThreadView";
import LocalThreadTools from "./LocalThreadTools";
import MemoryPanel from "./MemoryPanel";

interface Pending {
  id: string;
  name: string;
  mime: string;
  url: string;
  dataUrl?: string;
  blob: Blob;
}

export default function LocalChatWorkspace() {
  const { t, i18n } = useTranslation();
  const ws = useLocalWorkspace();
  const char = ws.activeCharacter;
  const activeId = char?.id ?? "";
  const [draft, setDraftState] = useState(() =>
    char ? loadDraft(char.id) : "",
  );
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [showProvider, setShowProvider] = useState(false);
  const [showSearch, setShowSearch] = useState(false);
  const [copiedId, setCopiedId] = useState("");
  const [charModal, setCharModal] = useState<{
    open: boolean;
    editing: LocalCharacter | null;
  }>({ open: false, editing: null });
  const [statusNote, setStatusNote] = useState("");
  const [crisisVisible, setCrisisVisible] = useState(false);
  const [showMemory, setShowMemory] = useState(false);
  const [confirm, setConfirm] = useState<null | "wipe" | "clear">(null);
  const [deleteTarget, setDeleteTarget] = useState<string | null>(null);
  const [showPersona, setShowPersona] = useState(false);
  const [theme, setTheme] = useState(() => {
    try {
      return window.localStorage.getItem("uwuchat_local_theme") ?? "dark";
    } catch {
      return "dark";
    }
  });
  const [persona, setPersonaState] = useState<UserPersona>(loadPersona);
  const [pending, setPending] = useState<Pending[]>([]);
  const [attachWarn, setAttachWarn] = useState("");
  const [imageBusy, setImageBusy] = useState("");
  const [autoRead, setAutoRead] = useState(false);
  const [syncOptIn, setSyncOptIn] = useState<boolean>(() => {
    try {
      return (
        window.localStorage.getItem("uwuchat_local_v1_sync_optin") === "1"
      );
    } catch {
      return false;
    }
  });
  const [lastSyncedAt, setLastSyncedAt] = useState("");
  const [conflictCount, setConflictCount] = useState(0);
  const endRef = useRef<HTMLDivElement>(null);
  const abortRef = useRef<AbortController | null>(null);
  const voice = useVoice({
    providerKind: ws.provider.kind,
    engineOrigin: ws.provider.baseUrl,
    token: ws.provider.apiKey,
    voiceId: char?.voiceId,
    autoRead,
  });

  const providerReady =
    ws.provider.kind !== "openrouter" || Boolean(ws.provider.apiKey.trim());
  const sendBlocked = Boolean(ws.storageError);
  const visionCapable = ws.provider.kind !== "airunner";
  const attachmentUrls = useMemo(
    () => Object.fromEntries(pending.map((p) => [p.id, p.url])),
    [pending],
  );
  const visionImages: VisionImageInput[] = useMemo(
    () =>
      pending
        .filter((p) => p.mime.startsWith("image/") && p.dataUrl)
        .map((p) => ({ blobId: p.id, dataUrl: p.dataUrl ?? "", mime: p.mime })),
    [pending],
  );
  const personaBlock = useMemo(() => personaPromptBlock(persona), [persona]);

  const session = useLocalChatSession({
    char,
    provider: ws.provider,
    providerReady,
    sendBlocked,
    activeMessages: ws.activeMessages,
    setThreadMessages: ws.setThreadMessages,
    regenerateFrom: ws.regenerateFrom,
    onCrisis: () => setCrisisVisible(true),
    requestFailedText: t("localChat.banners.request_failed"),
    personaBlock,
    visionImages,
    visionCapable,
    onAssistantReply: (text, reasoning) => {
      if (detectCrisisTheme(`${text}\n${reasoning}`)) setCrisisVisible(true);
      if (autoRead && text.trim()) void voice.speak(text);
    },
  });

  const search = useThreadSearch(
    ws.characters,
    ws.threads,
    char?.id,
    ws.setActiveId,
  );

  const setDraft = (v: string) => {
    setDraftState(v);
    if (char) saveDraft(char.id, v);
  };

  useEffect(() => {
    setDraftState(char ? loadDraft(char.id) : "");
    for (const p of pending) revokeObjectUrl(p.id);
    setPending([]);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeId]);

  useEffect(
    () => () => {
      abortRef.current?.abort();
      revokeAllObjectUrls();
    },
    [],
  );

  useEffect(() => {
    try {
      window.localStorage.setItem("uwuchat_local_theme", theme);
    } catch {
      // Ignore storage failures; theme is best-effort.
    }
  }, [theme]);

  useEffect(() => {
    if (!showSearch) return;
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [ws.activeMessages.length, session.streaming, showSearch]);

  const handleSelectCharacter = (id: string) => {
    session.stop();
    voice.stop();
    ws.setActiveId(id);
  };

  const handleCopy = async (msgId: string) => {
    const target = (char ? (ws.threads[char.id] ?? []) : []).find(
      (m) => m.id === msgId,
    );
    if (!target) return;
    const ok = await copyTextToClipboard(messageText(target));
    setCopiedId(msgId);
    window.setTimeout(() => setCopiedId(""), 1400);
    setStatusNote(ok ? t("localChat.message.copied") : t("localChat.banners.request_failed"));
  };

  const handleSaveEdit = (msgId: string, text: string) => {
    if (!char) return;
    try {
      ws.editMessage(char.id, msgId, text);
    } catch {
      setStatusNote(t("localChat.message.empty_error"));
    }
  };

  const handleDelete = (msgId: string) => {
    if (!char) return;
    setDeleteTarget(msgId);
  };

  const doDeleteConfirm = () => {
    if (char && deleteTarget) ws.deleteMessage(char, deleteTarget);
    setDeleteTarget(null);
  };

  const handleRegenerateFrom = async (msgId: string) => {
    if (!char) return;
    const full = ws.threads[char.id] ?? [];
    const idx = full.findIndex((m) => m.id === msgId);
    if (idx === -1) return;
    const branch = full[idx].branchId ?? null;
    const trunk = ws.activeMessages.filter((m) => {
      const pos = full.findIndex((x) => x.id === m.id);
      return pos !== -1 && pos < idx && (full[pos].branchId ?? null) === branch;
    });
    await session.regenerateFromMsg(char, trunk, msgId);
  };

  const appendLocal = (role: "user" | "assistant", content: string) => {
    if (!char) return;
    ws.setThreadMessages(char.id, (prev) => [
      ...prev,
      textMessage(
        `local-${uuidv4()}`,
        role,
        content,
        new Date().toISOString(),
      ),
    ]);
  };

  const handleSlash = async (text: string) => {
    if (!char) return;
    appendLocal("user", text);
    const parsed = parseSlashInput(text);
    if (!parsed || !parsed.ok || !parsed.name) {
      appendLocal("assistant", t("localChat.commands.unknown_hint"));
      return;
    }
    let endpoint = "";
    try {
      endpoint = window.localStorage.getItem("uwuchat_local_v1_search") ?? "";
    } catch {
      endpoint = "";
    }
    const res = await runSlashCommand(parsed.name, parsed.arg, {
      character: char as unknown as CharacterLike,
      searchEndpoint: endpoint,
      listMemories: () => listFacts(char.id).map((f) => f.text),
      remember: (fact) => {
        try {
          addFact(char.id, fact);
        } catch {
          // Ignore quota/validation failures; result text reports outcome.
        }
      },
      forget: (fact) => {
        for (const entry of listFacts(char.id)) {
          if (entry.text === fact) {
            try {
              deleteFact(entry.id);
            } catch {
              // Ignore storage failures on best-effort cleanup.
            }
          }
        }
      },
    });
    const suffix = res.sources?.length
      ? `\n${res.sources.map((u) => `- ${u}`).join("\n")}`
      : "";
    appendLocal("assistant", `${res.text}${suffix}`);
  };

  const handleSend = async () => {
    const text = draft.trim();
    if ((!text && pending.length === 0) || !char) return;
    if (text.startsWith("/") && pending.length === 0) {
      setDraft("");
      saveDraft(char.id, "");
      await handleSlash(text);
      return;
    }
    if (sendBlocked) return;
    voice.stop();
    if (pending.length > 0 && !visionCapable) {
      setAttachWarn(t("localChat.attach.non_vision_warn"));
    }
    if (detectCrisisTheme(text)) setCrisisVisible(true);
    const parts: MessagePart[] = pending.map((p) =>
      p.mime.startsWith("image/")
        ? { kind: "image", blobId: p.id, mime: p.mime, name: p.name }
        : { kind: "file", blobId: p.id, name: p.name, mime: p.mime },
    );
    const userMsg: LocalMessage = {
      id: `usr-${uuidv4()}`,
      role: "user",
      parts: parts.length > 0 ? parts : [{ kind: "text", text }],
      createdAt: new Date().toISOString(),
    };
    if (parts.length > 0 && text) {
      userMsg.parts = [{ kind: "text", text }, ...parts];
    }
    const nextHistory = [...ws.activeMessages, userMsg];
    setDraft("");
    saveDraft(char.id, "");
    for (const p of pending) revokeObjectUrl(p.id);
    setPending([]);
    ws.setThreadMessages(char.id, () => nextHistory);
    await session.generate(char, nextHistory);
  };

  const handleFiles = async (files: FileList | File[]) => {
    setAttachWarn("");
    for (const file of [...files] as File[]) {
      try {
        const valid = await validateAttachmentFile(
          file as Blob & { name?: string; type?: string },
          pending.length,
        );
        const url = URL.createObjectURL(valid.blob);
        let dataUrl: string | undefined;
        if (valid.mime.startsWith("image/")) {
          try {
            dataUrl = await blobToDataUrl(valid.blob);
          } catch {
            dataUrl = undefined;
          }
        }
        setPending((prev) => [
          ...prev,
          {
            id: valid.blobId,
            name: valid.name,
            mime: valid.mime,
            url,
            dataUrl,
            blob: valid.blob,
          },
        ]);
      } catch (err) {
        setAttachWarn(
          err instanceof Error ? err.message : t("localChat.attach.rejected"),
        );
        break;
      }
    }
  };

  const handleMic = () => {
    if (voice.state !== "idle") {
      voice.stop();
      return;
    }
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
      rec.ondataavailable = (e) => {
        if (e.data.size) chunks.push(e.data);
      };
      rec.onstop = async () => {
        stream.getTracks().forEach((tr) => tr.stop());
        const blob = new Blob(chunks, { type: rec.mimeType || "audio/webm" });
        try {
          const text = await voice.transcribeBlob(blob);
          if (text) setDraft([draft, text].filter(Boolean).join(" "));
          else setAttachWarn(t("localChat.voice.empty_transcript"));
        } catch {
          setAttachWarn(t("localChat.voice.stt_failed"));
        }
      };
      rec.start();
      setTimeout(() => {
        if (rec.state !== "inactive") rec.stop();
      }, 15000);
    } catch {
      setAttachWarn(t("localChat.voice.mic_denied"));
    }
  };

  const handleGenerateImage = async () => {
    if (!char || imageBusy) return;
    const prompt = draft.trim() || t("localChat.art.default_prompt");
    if (ws.provider.kind !== "airunner") {
      setAttachWarn(t("localChat.art.airunner_only"));
      return;
    }
    const ctl = new AbortController();
    abortRef.current = ctl;
    setImageBusy(prompt);
    try {
      const jobId = await startArtJob(
        ws.provider.baseUrl,
        ws.provider.apiKey,
        prompt,
        "zimage",
      );
      await pollArtJob(ws.provider.baseUrl, ws.provider.apiKey, jobId, ctl.signal);
      const blob = await fetchArtResult(
        ws.provider.baseUrl,
        ws.provider.apiKey,
        jobId,
      );
      const url = URL.createObjectURL(blob);
      const blobId = `art-${Date.now()}`;
      setPending((prev) => [
        ...prev,
        { id: blobId, name: "generated.png", mime: "image/png", url, blob },
      ]);
      setStatusNote(t("localChat.art.ready_note"));
    } catch (err) {
      if (ctl.signal.aborted) {
        try {
          await cancelArtJob(ws.provider.baseUrl, ws.provider.apiKey, imageBusy);
        } catch {
          // Ignore cancel failures on abort.
        }
      }
      setAttachWarn(
        err instanceof Error ? err.message : t("localChat.art.failed"),
      );
    } finally {
      setImageBusy("");
      abortRef.current = null;
    }
  };

  const handleExport = async () => {
    const json = await ws.exportJson(false);
    const blob = new Blob([json], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "uwuchat-local-backup.json";
    a.click();
    URL.revokeObjectURL(url);
    setStatusNote(t("localChat.banners.exported_note"));
  };

  const handleImport = async (raw: string) => {
    try {
      setStatusNote(await ws.importWorkspaceJson(raw));
    } catch (err) {
      setStatusNote(
        err instanceof Error ? err.message : t("localChat.banners.import_error"),
      );
    }
  };

  const doWipe = async () => {
    abortRef.current?.abort();
    session.stop();
    voice.stop();
    await ws.wipeAllData();
    setConfirm(null);
    setStatusNote(t("localChat.banners.wiped_note"));
  };

  const doClear = () => {
    if (char) ws.clearThread(char);
    setConfirm(null);
  };

  return (
    <div className={`${styles.shell} ${theme === "light" ? styles.themeLight : ""}`}>
      <LocalSidebar
        open={sidebarOpen}
        onCloseMobile={() => setSidebarOpen(false)}
        characters={ws.characters}
        threads={ws.threads}
        activeId={char?.id ?? ""}
        provider={ws.provider}
        providerReady={providerReady}
        onSelect={handleSelectCharacter}
        onNewCharacter={() => setCharModal({ open: true, editing: null })}
        onOpenProvider={() => setShowProvider(true)}
        onExport={() => void handleExport()}
        onImportText={(raw) => void handleImport(raw)}
        onWipe={() => setConfirm("wipe")}
      />

      <main className={styles.main}>
        <LocalChatHeader
          character={char}
          onOpenMobileSidebar={() => setSidebarOpen(true)}
          onEditCharacter={() => setCharModal({ open: true, editing: char })}
          onClearThread={() => setConfirm("clear")}
          onOpenProvider={() => setShowProvider(true)}
          onOpenMemory={() => setShowMemory(true)}
        />

        <div style={{ display: "flex", gap: 8, padding: "8px 20px 0" }}>
          <button
            type="button"
            className={styles.ghostBtn}
            onClick={() => setShowPersona(true)}
          >
            {t("localChat.ux.persona_btn")}
          </button>
          <button
            type="button"
            className={styles.ghostBtn}
            onClick={() => setTheme((v) => (v === "dark" ? "light" : "dark"))}
          >
            {t("localChat.ux.theme_btn")}
          </button>
          <button
            type="button"
            className={styles.ghostBtn}
            aria-pressed={autoRead}
            onClick={() => setAutoRead((v) => !v)}
          >
            {t("localChat.voice.auto_read")}
          </button>
        </div>

        <LocalChatBanners
          providerReady={providerReady}
          crisisVisible={crisisVisible}
          statusNote={statusNote || attachWarn || voice.lastError || imageBusy}
          storageError={ws.storageError}
          onRetrySave={ws.retrySave}
          onOpenProvider={() => setShowProvider(true)}
          onDismissCrisis={() => setCrisisVisible(false)}
          onClearStatus={() => {
            setStatusNote("");
            setAttachWarn("");
            voice.clearError();
          }}
        />

        <LocalThreadTools
          showSearch={showSearch}
          onToggleSearch={() => setShowSearch((v) => !v)}
          branchList={ws.branchList}
          activeBranch={ws.activeBranch}
          onSelectBranch={ws.setActiveBranch}
          searchQuery={search.query}
          onQueryChange={search.setQuery}
          searchGlobal={search.global}
          onGlobalChange={search.setGlobal}
          hits={search.hits}
          searchPos={search.pos}
          onJump={search.jump}
          onCloseSearch={() => {
            setShowSearch(false);
            search.close();
          }}
        />

        <SlashSuggest draft={draft} onPick={setDraft} />
        <SyncStatusPanel
          lastSyncedAt={lastSyncedAt}
          pendingCount={0}
          conflictCount={conflictCount}
          enabled={syncOptIn}
        />
        {!syncOptIn && (
          <button
            type="button"
            className={styles.ghostBtn}
            onClick={() => {
              try {
                window.localStorage.setItem(
                  "uwuchat_local_v1_sync_optin",
                  "1",
                );
              } catch {
                // Ignore storage exceptions.
              }
              setSyncOptIn(true);
              setLastSyncedAt(new Date().toISOString());
              setConflictCount(0);
            }}
          >
            {t("localChat.sync.enable_btn")}
          </button>
        )}
        <LocalThreadView
          messages={ws.activeMessages}
          character={char}
          highlightQuery={search.global ? "" : search.query}
          copiedId={copiedId}
          onCopy={handleCopy}
          onSaveEdit={handleSaveEdit}
          onDelete={handleDelete}
          onRetry={session.retryMessage}
          onRegenerate={handleRegenerateFrom}
          endRef={endRef}
          locale={i18n.language}
          attachmentUrls={attachmentUrls}
          onSpeak={(text) => void voice.speak(text)}
          speaking={voice.state === "speaking"}
        />

        <LocalChatComposer
          characterName={char.name}
          modelLabel={ws.provider.model}
          draft={draft}
          setDraft={setDraft}
          streaming={session.streaming}
          onSend={() => void handleSend()}
          onStop={() => {
            session.stop();
            voice.stop();
          }}
          onRetry={() => void session.regenerateLast()}
          onOpenProvider={() => setShowProvider(true)}
          pending={pending}
          onPickFiles={(f) => void handleFiles(f)}
          onRemovePending={(id) => {
            revokeObjectUrl(id);
            setPending((prev) => prev.filter((p) => p.id !== id));
          }}
          onPasteFiles={(f) => void handleFiles(f)}
          micOn={voice.state === "listening"}
          browserVoice={ws.provider.kind !== "airunner"}
          onMicToggle={handleMic}
          voiceLabel={
            voice.state === "listening"
              ? t("localChat.voice.stop_btn")
              : t("localChat.voice.mic_btn")
          }
          onGenerateImage={() => void handleGenerateImage()}
          imageBusy={Boolean(imageBusy)}
        />
      </main>

      <LocalChatOverlays
        consentAccepted={ws.consent.accepted}
        onAcceptConsent={ws.acceptConsent}
        showProvider={showProvider}
        provider={ws.provider}
        onSaveProvider={ws.saveProvider}
        onCloseProvider={() => setShowProvider(false)}
        charModalOpen={charModal.open}
        charModalEditing={charModal.editing}
        onCloseCharModal={() => setCharModal({ open: false, editing: null })}
        onSaveCharacter={(editing, data) =>
          editing
            ? ws.updateCharacter({ ...editing, ...data })
            : ws.createCharacter(data)
        }
        onDeleteCharacter={ws.deleteCharacter}
      />
      {showMemory && char && (
        <MemoryPanel
          characterId={char.id}
          characterName={char.name}
          onClose={() => setShowMemory(false)}
        />
      )}
      {showPersona && (
        <div
          className={styles.modalBackdrop}
          role="presentation"
          onClick={() => setShowPersona(false)}
        >
          <div
            className={styles.modalCard}
            role="dialog"
            aria-modal="true"
            aria-label={t("localChat.ux.persona_title")}
            onClick={(e) => e.stopPropagation()}
          >
            <h2 className={styles.modalTitle}>
              {t("localChat.ux.persona_title")}
            </h2>
            <p className={styles.modalDesc}>{t("localChat.ux.persona_desc")}</p>
            <label className={styles.field}>
              {t("localChat.ux.persona_name")}
              <input
                className={styles.input}
                value={persona.displayName}
                onChange={(e) =>
                  setPersonaState({ ...persona, displayName: e.target.value })
                }
              />
            </label>
            <label className={styles.field}>
              {t("localChat.ux.persona_pronouns")}
              <input
                className={styles.input}
                value={persona.pronouns}
                onChange={(e) =>
                  setPersonaState({ ...persona, pronouns: e.target.value })
                }
              />
            </label>
            <label className={styles.field}>
              {t("localChat.ux.persona_note")}
              <input
                className={styles.input}
                value={persona.note}
                onChange={(e) =>
                  setPersonaState({ ...persona, note: e.target.value })
                }
              />
            </label>
            <div className={styles.modalFooter}>
              <button
                type="button"
                className={styles.ghostBtn}
                onClick={() => setShowPersona(false)}
              >
                {t("common.cancel")}
              </button>
              <button
                type="button"
                className={styles.sendBtn}
                onClick={() => {
                  savePersona(persona);
                  setShowPersona(false);
                }}
              >
                {t("common.save")}
              </button>
            </div>
          </div>
        </div>
      )}
      {confirm === "wipe" && (
        <ConfirmModal
          title={t("localChat.ux.wipe_title")}
          body={t("localChat.banners.wipe_confirm")}
          confirmLabel={t("localChat.sidebar.wipe_btn")}
          onConfirm={() => void doWipe()}
          onCancel={() => setConfirm(null)}
        />
      )}
      {confirm === "clear" && (
        <ConfirmModal
          title={t("localChat.ux.clear_title")}
          body={t("localChat.ux.clear_body")}
          confirmLabel={t("localChat.header.clear_btn")}
          onConfirm={doClear}
          onCancel={() => setConfirm(null)}
        />
      )}
      {deleteTarget && (
        <ConfirmModal
          title={t("localChat.message.delete")}
          body={t("localChat.message.delete_confirm")}
          confirmLabel={t("localChat.message.delete")}
          onConfirm={doDeleteConfirm}
          onCancel={() => setDeleteTarget(null)}
        />
      )}
    </div>
  );
}
