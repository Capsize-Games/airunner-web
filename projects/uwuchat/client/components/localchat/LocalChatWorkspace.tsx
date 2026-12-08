import "../../i18n";
import { useState } from "react";
import { useLocalWorkspaceController } from "../../hooks/useLocalWorkspaceController";
import type { LocalCharacter } from "../../local_workspace/types";
import IdentityNostrModal from "./IdentityNostrModal";
import LocalChatBanners from "./LocalChatBanners";
import LocalChatComposer from "./LocalChatComposer";
import LocalChatHeader from "./LocalChatHeader";
import LocalChatOverlays from "./LocalChatOverlays";
import styles from "./LocalChatWorkspace.module.css";
import LocalSidebar from "./LocalSidebar";
import LocalThreadTools from "./LocalThreadTools";
import LocalThreadView from "./LocalThreadView";
import SlashSuggest from "./SlashSuggest";
import SyncStatusPanel from "./SyncStatusPanel";

export default function LocalChatWorkspace() {
  const c = useLocalWorkspaceController();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [showProvider, setShowProvider] = useState(false);
  const [showSearch, setShowSearch] = useState(false);
  const [charModal, setCharModal] = useState<{ open: boolean; editing: LocalCharacter | null }>({
    open: false,
    editing: null,
  });
  const [showMemory, setShowMemory] = useState(false);
  const [confirm, setConfirm] = useState<null | "wipe" | "clear">(null);
  const [deleteTarget, setDeleteTarget] = useState<string | null>(null);
  const [showPersona, setShowPersona] = useState(false);
  const [showIdentity, setShowIdentity] = useState(false);
  const { ws, char, voice, media, session, sync, search, t } = c;

  return (
    <div className={`${styles.shell} ${c.theme === "light" ? styles.themeLight : ""}`}>
      <LocalSidebar
        open={sidebarOpen}
        onCloseMobile={() => setSidebarOpen(false)}
        characters={ws.characters}
        threads={ws.threads}
        branches={ws.branches}
        activeId={c.activeId}
        provider={ws.provider}
        providerReady={c.providerReady}
        onSelect={(id) => {
          session.stop();
          voice.stop();
          ws.setActiveId(id);
        }}
        onNewCharacter={() => setCharModal({ open: true, editing: null })}
        onOpenProvider={() => setShowProvider(true)}
        onExport={(inc) => void c.handleExport(inc)}
        onImportText={c.handleImportText}
        onImportError={c.setStatusNote}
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
          onOpenIdentity={() => setShowIdentity(true)}
        />
        <div className={styles.topUtilityBar}>
          <button type="button" className={styles.ghostBtn} onClick={() => setShowPersona(true)}>
            {t("localChat.ux.persona_btn")}
          </button>
          <button type="button" className={styles.ghostBtn} onClick={c.toggleTheme}>
            {t("localChat.ux.theme_btn")}
          </button>
          <button
            type="button"
            className={styles.ghostBtn}
            aria-pressed={c.autoRead}
            onClick={c.toggleAutoRead}
          >
            {t("localChat.voice.auto_read")}
          </button>
        </div>

        <LocalChatBanners
          providerReady={c.providerReady}
          crisisVisible={c.crisisVisible}
          statusNote={c.bannerNote}
          storageError={ws.storageError}
          onRetrySave={ws.retrySave}
          onOpenProvider={() => setShowProvider(true)}
          onDismissCrisis={() => c.setCrisisVisible(false)}
          onClearStatus={() => {
            c.setStatusNote("");
            media.clearAttachWarn();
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
        <SlashSuggest draft={c.draft} onPick={c.setDraft} />
        <SyncStatusPanel
          lastSyncedAt={sync.lastSyncedAt}
          pendingCount={sync.pendingCount}
          conflictCount={sync.conflicts.length}
          enabled={sync.enabled}
          busy={sync.busy}
          conflicts={sync.conflicts}
          onEnable={sync.enableSync}
          onExportEncrypted={sync.exportEncryptedSync}
          onImportMerge={sync.importAndMergeSync}
          onResolveConflict={sync.resolveConflict}
          onExportCharacter={sync.exportPortableCharacter}
          nodeOrigin={sync.nodeOrigin}
          onNodeOriginChange={sync.setNodeOrigin}
          devices={sync.devices}
          hasPairedNode={sync.hasPairedNode}
          onPairNode={sync.pairLocalNode}
          onPushNode={sync.pushToPairedNode}
          onPullNode={sync.pullFromPairedNode}
          onRevokeDevice={sync.revokePairedDevice}
        />
        <LocalThreadView
          messages={ws.activeMessages}
          character={char}
          highlightQuery={search.query}
          copiedId={c.copiedId}
          streaming={session.streaming}
          showSearch={showSearch}
          onCopy={(id) => void c.handleCopy(id)}
          onSaveEdit={c.handleSaveEdit}
          onDelete={(id) => setDeleteTarget(id)}
          onRetry={(id) => void session.retryMessage(id)}
          onRegenerate={(id) => void c.handleRegenerateFrom(id)}
          locale={c.locale}
          attachmentUrls={media.attachmentUrls}
          onSpeak={(text) => void voice.speak(text)}
          onStopSpeech={voice.stop}
          speaking={voice.state === "speaking"}
          voiceBackend={voice.activeBackend}
        />
        <LocalChatComposer
          characterName={char.name}
          modelLabel={ws.provider.model}
          draft={c.draft}
          setDraft={(v) => {
            if (voice.state === "speaking") voice.stop();
            c.setDraft(v);
          }}
          streaming={session.streaming}
          sendBlocked={c.sendBlocked}
          onSend={() => void c.handleSend()}
          onStop={() => {
            session.stop();
            voice.stop();
            media.cancelImageGen();
          }}
          onRetry={() => void session.regenerateLast()}
          onOpenProvider={() => setShowProvider(true)}
          pending={media.pending}
          onPickFiles={(f) => void media.handleFiles(f)}
          onRemovePending={media.removePending}
          onPasteFiles={(f) => void media.handleFiles(f)}
          micOn={voice.state === "listening"}
          browserVoice={voice.activeBackend === "browser"}
          onMicToggle={c.handleMic}
          voiceLabel={
            voice.state === "listening"
              ? t("localChat.voice.stop_btn")
              : t("localChat.voice.mic_btn")
          }
          onGenerateImage={() => void media.handleGenerateImage(c.draft)}
          onCancelImage={media.cancelImageGen}
          imageBusy={media.imageBusy}
          imageProgress={media.imageProgress}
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
          editing ? ws.updateCharacter({ ...editing, ...data }) : ws.createCharacter(data)
        }
        onDeleteCharacter={c.handleDeleteCharacter}
        showMemory={showMemory}
        activeChar={char}
        onCloseMemory={() => setShowMemory(false)}
        showPersona={showPersona}
        persona={c.persona}
        onSavePersona={c.updatePersona}
        onClosePersona={() => setShowPersona(false)}
        confirm={confirm}
        onConfirmWipe={() => void c.handleWipe().then(() => setConfirm(null))}
        onConfirmClear={() => {
          c.handleClear();
          setConfirm(null);
        }}
        onCancelConfirm={() => setConfirm(null)}
        deleteTarget={deleteTarget}
        onConfirmDeleteMsg={() => {
          if (deleteTarget) c.handleDeleteMsg(deleteTarget);
          setDeleteTarget(null);
        }}
        onCancelDeleteMsg={() => setDeleteTarget(null)}
      />
      {showIdentity && (
        <IdentityNostrModal onClose={() => setShowIdentity(false)} />
      )}
    </div>
  );
}
