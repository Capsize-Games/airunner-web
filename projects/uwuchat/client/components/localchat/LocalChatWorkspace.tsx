import { useEffect, useRef, useState } from "react";
import { useLocalWorkspace } from "../../hooks/useLocalWorkspace";
import { detectCrisisTheme } from "../../local_workspace/crisisDetector";
import { streamDirectChat } from "../../local_workspace/directChatClient";
import type { LocalCharacter, LocalMessage } from "../../local_workspace/types";
import CharacterModal from "./CharacterModal";
import ConsentGateModal from "./ConsentGateModal";
import LocalChatComposer from "./LocalChatComposer";
import LocalChatHeader from "./LocalChatHeader";
import styles from "./LocalChatWorkspace.module.css";
import LocalMessageBubble from "./LocalMessageBubble";
import LocalSidebar from "./LocalSidebar";
import ProviderSetupModal from "./ProviderSetupModal";

export default function LocalChatWorkspace() {
  const ws = useLocalWorkspace();
  const [draft, setDraft] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [showProvider, setShowProvider] = useState(false);
  const [charModal, setCharModal] = useState<{
    open: boolean;
    editing: LocalCharacter | null;
  }>({ open: false, editing: null });
  const [statusNote, setStatusNote] = useState("");
  const [crisisVisible, setCrisisVisible] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const endRef = useRef<HTMLDivElement>(null);

  const char = ws.activeCharacter;
  const providerReady =
    ws.provider.kind !== "openrouter" || Boolean(ws.provider.apiKey.trim());

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [ws.activeMessages.length, streaming]);

  const runGeneration = async (history: LocalMessage[]) => {
    if (!char) return;
    const replyId = `bot-${Date.now()}`;
    const controller = new AbortController();
    abortRef.current = controller;
    setStreaming(true);
    ws.setThreadMessages(char.id, (prev) => [
      ...prev,
      {
        id: replyId,
        role: "assistant",
        content: "",
        createdAt: new Date().toISOString(),
      },
    ]);
    try {
      const full = await streamDirectChat({
        config: ws.provider,
        character: char,
        history,
        signal: controller.signal,
        onToken: (acc) => {
          ws.setThreadMessages(char.id, (prev) =>
            prev.map((m) => (m.id === replyId ? { ...m, content: acc } : m)),
          );
        },
      });
      if (detectCrisisTheme(full)) setCrisisVisible(true);
    } catch (err) {
      const text = err instanceof Error ? err.message : "Request failed.";
      ws.setThreadMessages(char.id, (prev) =>
        prev.map((m) =>
          m.id === replyId ? { ...m, content: text, error: true } : m,
        ),
      );
    } finally {
      abortRef.current = null;
      setStreaming(false);
    }
  };

  const handleSend = async () => {
    const text = draft.trim();
    if (!text || streaming || !char) return;
    if (detectCrisisTheme(text)) setCrisisVisible(true);
    const userMsg: LocalMessage = {
      id: `usr-${Date.now()}`,
      role: "user",
      content: text,
      createdAt: new Date().toISOString(),
    };
    const nextHistory = [...ws.activeMessages, userMsg];
    setDraft("");
    ws.setThreadMessages(char.id, () => nextHistory);
    await runGeneration(nextHistory);
  };

  const handleRegenerate = async () => {
    if (streaming || !char || ws.activeMessages.length === 0) return;
    const trimmed = [...ws.activeMessages];
    if (trimmed[trimmed.length - 1]?.role === "assistant") trimmed.pop();
    if (!trimmed.some((m) => m.role === "user")) return;
    ws.setThreadMessages(char.id, () => trimmed);
    await runGeneration(trimmed);
  };

  const handleExport = () => {
    const blob = new Blob([ws.exportJson(false)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "uwuchat-local-backup.json";
    a.click();
    URL.revokeObjectURL(url);
    setStatusNote("Exported local backup (API key excluded for safety).");
  };

  const handleImport = (raw: string) => {
    try {
      setStatusNote(ws.importWorkspaceJson(raw));
    } catch (err) {
      setStatusNote(
        err instanceof Error ? err.message : "Could not read backup file.",
      );
    }
  };

  const handleWipe = () => {
    if (
      window.confirm(
        "Permanently delete all local UwUChat characters, chats, and saved keys from this browser?",
      )
    ) {
      ws.wipeAllData();
      setStatusNote("All browser-local data deleted.");
    }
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
        onSelect={ws.setActiveId}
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
          onClearThread={() => ws.clearThread(char)}
          onOpenProvider={() => setShowProvider(true)}
        />

        {!providerReady && (
          <div className={`${styles.banner} ${styles.setupBanner}`}>
            <span>
              Connect your own <strong>OpenRouter key</strong> or local{" "}
              <strong>AI Runner engine</strong> to start chatting — free, zero
              account.
            </span>
            <button
              type="button"
              className={styles.sendBtn}
              onClick={() => setShowProvider(true)}
            >
              Connect Model
            </button>
          </div>
        )}

        {crisisVisible && (
          <div className={`${styles.banner} ${styles.crisisBanner}`} role="status">
            <span>
              <strong>Support is available:</strong> Call or text{" "}
              <strong>988</strong> (US/Canada), text <strong>HOME</strong> to{" "}
              <strong>741741</strong>, or visit{" "}
              <a
                href="https://www.iasp.info/resources/Crisis_Centres/"
                target="_blank"
                rel="noreferrer"
                style={{ color: "#fde68a" }}
              >
                IASP Crisis Centres
              </a>
              . (Detected locally in your browser — never logged.)
            </span>
            <button
              type="button"
              className={styles.ghostBtn}
              onClick={() => setCrisisVisible(false)}
            >
              Dismiss
            </button>
          </div>
        )}

        {statusNote && (
          <div className={`${styles.banner} ${styles.setupBanner}`}>
            <span>{statusNote}</span>
            <button
              type="button"
              className={styles.ghostBtn}
              onClick={() => setStatusNote("")}
            >
              Close
            </button>
          </div>
        )}

        <section className={styles.messages} aria-label="Conversation">
          {ws.activeMessages.map((msg) => (
            <LocalMessageBubble key={msg.id} message={msg} character={char} />
          ))}
          <div ref={endRef} />
        </section>

        <LocalChatComposer
          characterName={char.name}
          modelLabel={ws.provider.model}
          draft={draft}
          setDraft={setDraft}
          streaming={streaming}
          onSend={handleSend}
          onStop={() => abortRef.current?.abort()}
          onRetry={handleRegenerate}
          onOpenProvider={() => setShowProvider(true)}
        />
      </main>

      {!ws.consent.accepted && <ConsentGateModal onAccept={ws.acceptConsent} />}
      {showProvider && (
        <ProviderSetupModal
          config={ws.provider}
          onSave={ws.saveProvider}
          onClose={() => setShowProvider(false)}
        />
      )}
      {charModal.open && (
        <CharacterModal
          editing={charModal.editing}
          onClose={() => setCharModal({ open: false, editing: null })}
          onSave={(data) =>
            charModal.editing
              ? ws.updateCharacter({ ...charModal.editing, ...data })
              : ws.createCharacter(data)
          }
          onDelete={
            charModal.editing ? (id) => ws.deleteCharacter(id) : undefined
          }
        />
      )}
    </div>
  );
}
