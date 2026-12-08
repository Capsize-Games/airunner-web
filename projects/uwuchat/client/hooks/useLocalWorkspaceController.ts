import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { detectCrisisTheme } from "../local_workspace/crisisDetector";
import { copyTextToClipboard } from "../local_workspace/messageOps";
import {
  loadDraft,
  loadPersona,
  personaPromptBlock,
  saveDraft,
  savePersona,
} from "../local_workspace/persona";
import { messageText, type LocalMessage, type MessagePart, type UserPersona } from "../local_workspace/types";
import { uuidv4 } from "../local_workspace/uuid";
import { loadTheme, saveTheme } from "../local_workspace/workspaceStore";
import { useLocalAttachmentsAndArt } from "./useLocalAttachmentsAndArt";
import { useLocalChatSession } from "./useLocalChatSession";
import { useLocalSlashCommands } from "./useLocalSlashCommands";
import { useLocalSyncPanel } from "./useLocalSyncPanel";
import { useLocalWorkspace } from "./useLocalWorkspace";
import { useThreadSearch } from "./useThreadSearch";
import { useVoice } from "./useVoice";
import { localizeVoiceError } from "./localAttachmentHelpers";

export function useLocalWorkspaceController() {
  const { t, i18n } = useTranslation();
  const ws = useLocalWorkspace();
  const char = ws.activeCharacter;
  const activeId = char?.id ?? "";
  const [draft, setDraftState] = useState(() => (char ? loadDraft(char.id) : ""));
  const draftRef = useRef(draft);
  draftRef.current = draft;

  const [copiedId, setCopiedId] = useState("");
  const [statusNote, setStatusNote] = useState("");
  const [crisisVisible, setCrisisVisible] = useState(false);
  const [theme, setTheme] = useState<string>(loadTheme);
  const [persona, setPersona] = useState<UserPersona>(loadPersona);
  const [autoRead, setAutoRead] = useState(false);

  const voice = useVoice({
    providerKind: ws.provider.kind,
    engineOrigin: ws.provider.baseUrl,
    token: ws.provider.apiKey,
    voiceId: char?.voiceId,
    autoRead,
    voiceEndpoint: ws.provider.voiceEndpoint,
  });

  const media = useLocalAttachmentsAndArt({
    activeId,
    provider: ws.provider,
    onStatusNote: setStatusNote,
  });

  const providerReady =
    ws.provider.kind !== "openrouter" || Boolean(ws.provider.apiKey.trim());
  const sendBlocked = Boolean(ws.storageError);
  const personaBlock = useMemo(() => personaPromptBlock(persona), [persona]);

  const session = useLocalChatSession({
    char,
    provider: ws.provider,
    providerReady,
    sendBlocked,
    activeBranch: ws.activeBranch,
    activeMessages: ws.activeMessages,
    setThreadMessages: ws.setThreadMessages,
    appendMessage: ws.appendMessage,
    updateMessage: ws.updateMessage,
    truncateThreadAfter: ws.truncateThreadAfter,
    regenerateFrom: ws.regenerateFrom,
    onCrisis: () => setCrisisVisible(true),
    onStatusNote: setStatusNote,
    requestFailedText: t("localChat.banners.request_failed"),
    personaBlock,
    visionImages: media.visionImages,
    visionCapable: media.visionCapable,
    onAssistantReply: (text, reasoning) => {
      if (detectCrisisTheme(`${text}\n${reasoning}`)) setCrisisVisible(true);
      if (autoRead && text.trim()) void voice.speak(text);
    },
  });

  const slash = useLocalSlashCommands({
    char,
    provider: ws.provider,
    activeBranch: ws.activeBranch,
    appendMessage: ws.appendMessage,
    generateSlashImage: media.generateSlashImage,
  });

  const sync = useLocalSyncPanel({
    characters: ws.characters,
    threads: ws.threads,
    activeCharacter: char,
    updateCharacter: ws.updateCharacter,
    importWorkspaceJson: ws.importWorkspaceJson,
    onStatusNote: setStatusNote,
  });

  const search = useThreadSearch(ws.characters, ws.threads, char?.id, ws.setActiveId, {
    activeBranch: ws.activeBranch,
    branches: ws.branches,
  });

  const setDraft = useCallback(
    (v: string) => {
      setDraftState(v);
      if (char) saveDraft(char.id, v);
    },
    [char],
  );

  useEffect(() => {
    setDraftState(char ? loadDraft(char.id) : "");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeId]);

  const handleSend = async () => {
    const text = draft.trim();
    if ((!text && media.pending.length === 0) || !char || sendBlocked) return;
    if (text.startsWith("/")) {
      setDraft("");
      await slash.runSlash(text);
      return;
    }
    voice.stop();
    if (detectCrisisTheme(text)) setCrisisVisible(true);
    const { parts, vision } = await media.commitPending();
    const userParts: MessagePart[] =
      parts.length > 0
        ? text
          ? [{ kind: "text", text }, ...parts]
          : parts
        : [{ kind: "text", text }];
    const userMsg: LocalMessage = {
      id: `usr-${uuidv4()}`,
      role: "user",
      parts: userParts,
      branchId: ws.activeBranch ?? undefined,
      createdAt: new Date().toISOString(),
    };
    setDraft("");
    ws.appendMessage(char.id, userMsg);
    await session.generate(char, [...ws.activeMessages, userMsg], undefined, vision);
  };

  const handleMic = () => {
    const httpVoice = voice.activeBackend === "airunner" || voice.activeBackend === "custom";
    if (voice.state === "listening") {
      if (httpVoice) void voice.stopMicRecording();
      else voice.stop();
      return;
    }
    if (voice.state === "thinking") {
      voice.stop();
      return;
    }
    if (voice.state === "speaking") voice.stop();
    const appendTranscript = (txt: string) =>
      setDraft([draftRef.current, txt].filter(Boolean).join(" "));
    if (httpVoice) void voice.startMicRecording(appendTranscript);
    else voice.listenOnce(appendTranscript);
  };

  const handleCopy = async (msgId: string) => {
    const target = (char ? (ws.threads[char.id] ?? []) : []).find((m) => m.id === msgId);
    if (!target) return;
    const ok = await copyTextToClipboard(messageText(target));
    setCopiedId(msgId);
    window.setTimeout(() => setCopiedId(""), 1400);
    setStatusNote(ok ? t("localChat.message.copied") : t("localChat.banners.request_failed"));
  };

  const handleRegenerateFrom = async (msgId: string) => {
    if (!char || sendBlocked) return;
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

  const handleExport = async (includeImages: boolean) => {
    const json = await ws.exportJson(false, includeImages);
    const blob = new Blob([json], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "uwuchat-local-backup.json";
    a.click();
    URL.revokeObjectURL(url);
    setStatusNote(t("localChat.banners.exported_note"));
  };

  return {
    t, locale: i18n.language, ws, char, activeId, draft, setDraft,
    copiedId, statusNote, setStatusNote, crisisVisible, setCrisisVisible,
    theme, toggleTheme: () => {
      const next = theme === "dark" ? "light" : "dark";
      setTheme(next);
      saveTheme(next);
    },
    persona, updatePersona: (next: UserPersona) => {
      setPersona(next);
      savePersona(next);
    },
    autoRead, toggleAutoRead: () => setAutoRead((v) => !v),
    voice, media, providerReady, sendBlocked, session, sync, search,
    bannerNote:
      statusNote || media.attachWarn || media.nonVisionWarn || localizeVoiceError(voice.lastError, t),
    handleSend, handleMic, handleCopy, handleRegenerateFrom, handleExport,
    handleImportText: (raw: string) =>
      void ws.importWorkspaceJson(raw).then(setStatusNote).catch((e) =>
        setStatusNote(e instanceof Error ? e.message : t("localChat.banners.import_error")),
      ),
    handleSaveEdit: (id: string, text: string) => {
      if (!char) return;
      try { ws.editMessage(char.id, id, text); } catch { setStatusNote(t("localChat.message.empty_error")); }
    },
    handleDeleteCharacter: (id: string) => {
      media.removeMessageBlobs(ws.threads[id] ?? []);
      ws.deleteCharacter(id);
    },
    handleWipe: async () => {
      media.cancelImageGen();
      session.stop();
      voice.stop();
      await ws.wipeAllData();
      setStatusNote(t("localChat.banners.wiped_note"));
    },
    handleClear: () => {
      if (!char) return;
      media.removeMessageBlobs(ws.threads[char.id] ?? []);
      ws.clearThread(char);
    },
    handleDeleteMsg: (id: string) => {
      if (!char) return;
      const target = (ws.threads[char.id] ?? []).find((m) => m.id === id);
      if (target) media.removeMessageBlobs([target]);
      ws.deleteMessage(char, id);
    },
  };
}
