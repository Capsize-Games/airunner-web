import "../../i18n";
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { useLocalWorkspace } from "../../hooks/useLocalWorkspace";
import { useLocalChatSession } from "../../hooks/useLocalChatSession";
import { useThreadSearch } from "../../hooks/useThreadSearch";
import { copyTextToClipboard } from "../../local_workspace/messageOps";
import { messageText } from "../../local_workspace/types";
import type { LocalCharacter } from "../../local_workspace/types";
import LocalChatBanners from "./LocalChatBanners";
import LocalChatComposer from "./LocalChatComposer";
import LocalChatHeader from "./LocalChatHeader";
import LocalChatOverlays from "./LocalChatOverlays";
import styles from "./LocalChatWorkspace.module.css";
import LocalSidebar from "./LocalSidebar";
import LocalThreadView from "./LocalThreadView";
import LocalThreadTools from "./LocalThreadTools";
import MemoryPanel from "./MemoryPanel";

export default function LocalChatWorkspace() {
  const { t } = useTranslation();
  const ws = useLocalWorkspace();
  const [draft, setDraft] = useState("");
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
  const endRef = useRef<HTMLDivElement>(null);

  const char = ws.activeCharacter;
  const providerReady =
    ws.provider.kind !== "openrouter" || Boolean(ws.provider.apiKey.trim());
  const sendBlocked = Boolean(ws.storageError);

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
  });

  const search = useThreadSearch(
    ws.characters,
    ws.threads,
    char?.id,
    ws.setActiveId,
  );

  useEffect(() => {
    if (!showSearch) return;
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [ws.activeMessages.length, session.streaming, showSearch]);

  const handleSelectCharacter = (id: string) => {
    session.stop();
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
    if (!window.confirm(t("localChat.message.delete_confirm"))) return;
    ws.deleteMessage(char, msgId);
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

  const handleSend = async () => {
    const text = draft.trim();
    if (!text) return;
    setDraft("");
    await session.send(text);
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

  const handleWipe = async () => {
    if (!window.confirm(t("localChat.banners.wipe_confirm"))) return;
    session.stop();
    await ws.wipeAllData();
    setStatusNote(t("localChat.banners.wiped_note"));
  };

  return (
    <div className={styles.shell}>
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
        onExport={handleExport}
        onImportText={handleImport}
        onWipe={handleWipe}
      />

      <main className={styles.main}>
        <LocalChatHeader
          character={char}
          onOpenMobileSidebar={() => setSidebarOpen(true)}
          onEditCharacter={() => setCharModal({ open: true, editing: char })}
          onClearThread={() => char && ws.clearThread(char)}
          onOpenProvider={() => setShowProvider(true)}
          onOpenMemory={() => setShowMemory(true)}
        />

        <LocalChatBanners
          providerReady={providerReady}
          crisisVisible={crisisVisible}
          statusNote={statusNote}
          storageError={ws.storageError}
          onRetrySave={ws.retrySave}
          onOpenProvider={() => setShowProvider(true)}
          onDismissCrisis={() => setCrisisVisible(false)}
          onClearStatus={() => setStatusNote("")}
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
        />

        <LocalChatComposer
          characterName={char.name}
          modelLabel={ws.provider.model}
          draft={draft}
          setDraft={setDraft}
          streaming={session.streaming}
          onSend={handleSend}
          onStop={session.stop}
          onRetry={session.regenerateLast}
          onOpenProvider={() => setShowProvider(true)}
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
    </div>
  );
}
