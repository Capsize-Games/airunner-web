import { useCallback, useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { deleteAvatarBlob, revokeAvatarUrl } from "../local_workspace/avatarStore";
import {
  DEFAULT_CONSENT,
  DEFAULT_PROVIDER,
  EMPTY_TOOL_PERMISSIONS,
  STARTER_CHARACTERS,
} from "../local_workspace/defaults";
import { listBranches, visibleMessages } from "../local_workspace/messageOps";
import {
  KEY_MEMORIES,
  KEY_SUMMARIES,
  deleteCharacterFacts,
  deleteCharacterSummaries,
} from "../local_workspace/memory";
import {
  KEY_ACTIVE_ID,
  KEY_CONSENT,
  hasStoredUwUChatData,
  loadStoredConsent,
  loadStoredProvider,
  migrateLocalCharacter,
  normalizeImportedWorkspace,
  persistStoredProvider,
  readStorageJson,
  writeStorageJson,
} from "../local_workspace/storage";
import {
  clearAllBrowserUwUChatData,
  exportBrowserWorkspaceJson,
  loadWorkspaceFromIDB,
  migrateLegacyToIDB,
} from "../local_workspace/workspaceStore";
import type {
  LocalCharacter,
  LocalConsent,
  LocalMessage,
  LocalProviderConfig,
} from "../local_workspace/types";
import { useLocalCharacters } from "./useLocalCharacters";
import { useLocalPersistence } from "./useLocalPersistence";
import { useLocalThreadOps } from "./useLocalThreadOps";

export {
  clearAllBrowserUwUChatData,
  exportBrowserWorkspaceJson,
} from "../local_workspace/workspaceStore";
export { estimateBrowserUwUChatBytes } from "../local_workspace/workspaceStore";

export function useLocalWorkspace() {
  const { t } = useTranslation();
  const [persisted, setPersisted] = useState<boolean>(hasStoredUwUChatData);
  const [ready, setReady] = useState(false);
  const [provider, setProviderState] =
    useState<LocalProviderConfig>(loadStoredProvider);
  const [consent, setConsentState] = useState<LocalConsent>(loadStoredConsent);
  const [bootError, setBootError] = useState(false);

  const markDirty = useCallback(() => setPersisted(true), []);
  const ops = useLocalThreadOps(markDirty, t("localChat.message.empty_error"));
  const { threads, branches } = ops;
  const roster = useLocalCharacters(
    markDirty,
    ops.seedThread,
    ops.dropCharacter,
    ops.replaceThreads,
  );
  const { characters, activeCharacter } = roster;

  const handleExternalWipe = useCallback(() => {
    setPersisted(false);
    roster.resetCharacters();
    ops.resetThreads();
    setProviderState(DEFAULT_PROVIDER);
    setConsentState(DEFAULT_CONSENT);
  }, [ops, roster]);

  const handleExternalWrite = useCallback(
    (loaded: {
      characters: typeof characters;
      threads: Record<string, LocalMessage[]>;
      branches: Record<string, string | null>;
    }) => {
      const ids = new Set(loaded.characters.map((c) => c.id));
      const savedId = readStorageJson<string>(KEY_ACTIVE_ID, "");
      roster.adoptCharacters(
        loaded.characters.map(migrateLocalCharacter),
        savedId,
        ids.has(savedId) ? savedId : (loaded.characters[0]?.id ?? ""),
      );
      ops.adoptThreads(loaded.threads, loaded.branches);
    },
    [ops, roster],
  );

  const persistence = useLocalPersistence(
    ready,
    persisted,
    characters,
    threads,
    branches,
    handleExternalWipe,
    handleExternalWrite,
  );

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        await migrateLegacyToIDB();
        const loaded = await loadWorkspaceFromIDB();
        if (cancelled) return;
        const savedId = readStorageJson<string>(KEY_ACTIVE_ID, "");
        const fallback = loaded.characters[0]?.id ?? STARTER_CHARACTERS[0].id;
        const ids = new Set(loaded.characters.map((c) => c.id));
        roster.adoptCharacters(
          loaded.characters.map(migrateLocalCharacter),
          savedId,
          ids.has(savedId) ? savedId : fallback,
        );
        ops.adoptThreads(loaded.threads, loaded.branches);
      } catch {
        if (!cancelled) setBootError(true);
      } finally {
        if (!cancelled) setReady(true);
      }
    })();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const saveProvider = useCallback((next: LocalProviderConfig) => {
    setPersisted(true);
    setProviderState(next);
    persistStoredProvider(next);
  }, []);

  const acceptConsent = useCallback(() => {
    setPersisted(true);
    const next = {
      accepted: true,
      acceptedAt: new Date().toISOString(),
      ageConfirmed18Plus: true,
      aiDisclosureConfirmed: true,
    };
    setConsentState(next);
    writeStorageJson(KEY_CONSENT, next);
  }, []);

  const createCharacter = useCallback(
    (input: Omit<LocalCharacter, "id" | "createdAt">) => {
      const withDefaults: Omit<LocalCharacter, "id" | "createdAt"> = {
        exampleDialogues: [],
        lore: [],
        toolPermissions: { ...EMPTY_TOOL_PERMISSIONS },
        ...input,
        updatedAt: new Date().toISOString(),
      };
      return roster.createCharacter(withDefaults);
    },
    [roster],
  );

  const updateCharacter = useCallback(
    (updated: LocalCharacter) => {
      roster.updateCharacter({
        ...updated,
        updatedAt: new Date().toISOString(),
      });
    },
    [roster],
  );

  const deleteCharacter = useCallback(
    (id: string) => {
      const target = characters.find((item) => item.id === id);
      if (target?.avatarBlobId) {
        revokeAvatarUrl(target.avatarBlobId);
        void deleteAvatarBlob(target.avatarBlobId).catch(() => {});
      }
      deleteCharacterFacts(id);
      deleteCharacterSummaries(id);
      roster.deleteCharacter(id);
    },
    [characters, roster],
  );

  const importWorkspaceJson = useCallback(
    async (raw: string): Promise<string> => {
      const normalized = normalizeImportedWorkspace(raw);
      setPersisted(true);
      roster.adoptCharacters(
        normalized.characters,
        normalized.characters[0].id,
        normalized.characters[0].id,
      );
      ops.replaceThreads(normalized.threads);
      writeStorageJson(KEY_MEMORIES, normalized.memories);
      writeStorageJson(KEY_SUMMARIES, normalized.summaries);
      writeStorageJson(KEY_ACTIVE_ID, normalized.characters[0].id);
      return t("localChat.banners.imported_note", {
        count: normalized.characters.length,
      });
    },
    [ops, roster, t],
  );

  const wipeAllData = useCallback(async () => {
    persistence.noteLocalWipe();
    setPersisted(false);
    await clearAllBrowserUwUChatData();
    roster.resetCharacters();
    ops.resetThreads();
    setProviderState(DEFAULT_PROVIDER);
    setConsentState(DEFAULT_CONSENT);
  }, [ops, roster, persistence]);

  const activeBranch = branches[activeCharacter?.id ?? ""] ?? null;
  const activeMessages = useMemo(() => {
    if (!activeCharacter) return [];
    return visibleMessages(threads[activeCharacter.id] ?? [], activeBranch);
  }, [threads, activeCharacter, activeBranch]);

  const branchList = useMemo(() => {
    if (!activeCharacter) return [];
    return listBranches(threads[activeCharacter.id] ?? []);
  }, [threads, activeCharacter]);

  const setActiveBranch = useCallback(
    (branchId: string | null) => {
      if (!activeCharacter) return;
      ops.setActiveBranch(activeCharacter.id, branchId);
    },
    [activeCharacter, ops],
  );

  const storageError = bootError ? "boot-failed" : persistence.storageError;

  return {
    characters,
    threads,
    activeCharacter,
    activeMessages,
    branchList,
    activeBranch,
    setActiveBranch,
    storageReady: ready,
    storageError,
    retrySave: persistence.retrySave,
    setActiveId: roster.setActiveId,
    provider,
    saveProvider,
    consent,
    acceptConsent,
    createCharacter,
    updateCharacter,
    deleteCharacter,
    setThreadMessages: ops.setThreadMessages,
    clearThread: ops.clearThread,
    editMessage: ops.editMessage,
    deleteMessage: ops.deleteMessage,
    truncateThreadAfter: ops.truncateThreadAfter,
    regenerateFrom: ops.regenerateFrom,
    exportJson: exportBrowserWorkspaceJson,
    importWorkspaceJson,
    wipeAllData,
  };
}

