import "../../i18n";
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { useLocalWorkspace } from "../../hooks/useLocalWorkspace";
import { parseSlashInput } from "../../local_workspace/tools";
import { runSlashCommand } from "../../local_workspace/toolBroker";
import { detectCrisisTheme } from "../../local_workspace/crisisDetector";
import { streamDirectChat } from "../../local_workspace/directChatClient";
import type { LocalCharacter, LocalMessage } from "../../local_workspace/types";
import CharacterModal from "./CharacterModal";
import ConsentGateModal from "./ConsentGateModal";
import LocalChatBanners from "./LocalChatBanners";
import LocalChatComposer from "./LocalChatComposer";
import LocalChatHeader from "./LocalChatHeader";
import styles from "./LocalChatWorkspace.module.css";
import LocalMessageBubble from "./LocalMessageBubble";
import LocalSidebar from "./LocalSidebar";
import SlashSuggest from "./SlashSuggest";
import SyncStatusPanel from "./SyncStatusPanel";
import ProviderSetupModal from "./ProviderSetupModal";

export default function LocalChatWorkspace() {
  const { t } = useTranslation();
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
  const [syncOptIn, setSyncOptIn] = useState<boolean>(() => {
    try {
      return window.localStorage.getItem("uwuchat_local_v1_sync_optin") === "1";
    } catch {
      return false;
    }
  });
  const [lastSyncedAt, setLastSyncedAt] = useState("");
  const [conflictCount, setConflictCount] = useState(0);
  const abortRef = useRef<AbortController | null>(null);
  const endRef = useRef<HTMLDivElement>(null);

  const char = ws.activeCharacter;
  const providerReady =
    ws.provider.kind !== "openrouter" || Boolean(ws.provider.apiKey.trim());

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [ws.activeMessages.length, streaming]);

  useEffect(() => () => abortRef.current?.abort(), []);

  const handleSelectCharacter = (id: string) => {
    abortRef.current?.abort();
    ws.setActiveId(id);
  };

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
      if (controller.signal.aborted) {
        if (!full.trim()) {
          ws.setThreadMessages(char.id, (prev) =>
            prev.filter((m) => m.id !== replyId),
          );
        }
        return;
      }
      if (detectCrisisTheme(full)) setCrisisVisible(true);
    } catch (err) {
      if (controller.signal.aborted) {
        ws.setThreadMessages(char.id, (prev) =>
          prev.filter((m) => m.id !== replyId || Boolean(m.content.trim())),
        );
        return;
      }
      const text =
        err instanceof Error
          ? err.message
          : t("localChat.banners.request_failed");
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

  const readFacts = (charId: string): string[] => {
    try {
      const raw = window.localStorage.getItem("uwuchat_local_v1_facts");
      const all = raw ? (JSON.parse(raw) as Record<string, string[]>) : {};
      return Array.isArray(all[charId]) ? all[charId] : [];
    } catch {
      return [];
    }
  };

  const writeFact = (charId: string, fact: string, remove: boolean) => {
    try {
      const raw = window.localStorage.getItem("uwuchat_local_v1_facts");
      const all = raw ? (JSON.parse(raw) as Record<string, string[]>) : {};
      const list = Array.isArray(all[charId]) ? all[charId] : [];
      all[charId] = remove
        ? list.filter((f) => f !== fact)
        : [...list, fact].slice(-200);
      window.localStorage.setItem("uwuchat_local_v1_facts", JSON.stringify(all));
    } catch {
      // Ignore storage exceptions.
    }
  };

  const appendLocal = (role: "user" | "assistant", content: string) => {
    if (!char) return;
    ws.setThreadMessages(char.id, (prev) => [
      ...prev,
      { id: `local-${Date.now()}-${role}`, role, content, createdAt: new Date().toISOString() },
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
      character: char as unknown as import("../../local_workspace/tools").CharacterLike,
      searchEndpoint: endpoint,
      listMemories: () => readFacts(char.id),
      remember: (fact) => writeFact(char.id, fact, false),
      forget: (fact) => writeFact(char.id, fact, true),
    });
    const suffix = res.sources?.length
      ? `\n${res.sources.map((u) => `- ${u}`).join("\n")}`
      : "";
    appendLocal("assistant", `${res.text}${suffix}`);
  };

  const handleSend = async () => {
    const text = draft.trim();
    if (!text || streaming || !char) return;
    if (text.startsWith("/")) {
      setDraft("");
      await handleSlash(text);
      return;
    }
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
    setStatusNote(t("localChat.banners.exported_note"));
  };

  const handleImport = (raw: string) => {
    try {
      setStatusNote(ws.importWorkspaceJson(raw));
    } catch (err) {
      setStatusNote(
        err instanceof Error ? err.message : t("localChat.banners.import_error"),
      );
    }
  };

  const handleWipe = () => {
    if (window.confirm(t("localChat.banners.wipe_confirm"))) {
      abortRef.current?.abort();
      ws.wipeAllData();
      setStatusNote(t("localChat.banners.wiped_note"));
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
          onClearThread={() => ws.clearThread(char)}
          onOpenProvider={() => setShowProvider(true)}
        />

        <LocalChatBanners
          providerReady={providerReady}
          crisisVisible={crisisVisible}
          statusNote={statusNote}
          onOpenProvider={() => setShowProvider(true)}
          onDismissCrisis={() => setCrisisVisible(false)}
          onClearStatus={() => setStatusNote("")}
        />

        <section className={styles.messages} aria-label="Conversation">
          {ws.activeMessages.map((msg) => (
            <LocalMessageBubble key={msg.id} message={msg} character={char} />
          ))}
          <div ref={endRef} />
        </section>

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
            onClick={() => {
              try {
                window.localStorage.setItem("uwuchat_local_v1_sync_optin", "1");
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
