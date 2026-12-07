import { useCallback, useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import {
  DEFAULT_CONSENT,
  DEFAULT_PROVIDER,
  STARTER_CHARACTERS,
} from "../local_workspace/defaults";
import {
  KEY_ACTIVE_ID,
  KEY_CHARS,
  KEY_CONSENT,
  KEY_THREADS,
  buildInitialThreads,
  clearAllBrowserUwUChatData,
  estimateBrowserUwUChatBytes,
  exportBrowserWorkspaceJson,
  hasStoredUwUChatData,
  loadStoredConsent,
  loadStoredProvider,
  normalizeImportedWorkspace,
  persistStoredProvider,
  readStorageJson,
  writeStorageJson,
} from "../local_workspace/storage";
import type {
  LocalCharacter,
  LocalConsent,
  LocalMessage,
  LocalProviderConfig,
} from "../local_workspace/types";

export {
  clearAllBrowserUwUChatData,
  estimateBrowserUwUChatBytes,
  exportBrowserWorkspaceJson,
};

export function useLocalWorkspace() {
  const { t } = useTranslation();
  const [persisted, setPersisted] = useState<boolean>(hasStoredUwUChatData);

  const [characters, setCharacters] = useState<LocalCharacter[]>(() => {
    const saved = readStorageJson<LocalCharacter[]>(KEY_CHARS, []);
    return saved.length > 0 ? saved : STARTER_CHARACTERS;
  });
  const [threads, setThreads] = useState<Record<string, LocalMessage[]>>(() =>
    buildInitialThreads(
      readStorageJson<LocalCharacter[]>(KEY_CHARS, STARTER_CHARACTERS),
      readStorageJson<Record<string, LocalMessage[]>>(KEY_THREADS, {}),
    ),
  );
  const [activeId, setActiveIdState] = useState<string>(
    () => readStorageJson<string>(KEY_ACTIVE_ID, "") || STARTER_CHARACTERS[0].id,
  );
  const [provider, setProviderState] =
    useState<LocalProviderConfig>(loadStoredProvider);
  const [consent, setConsentState] = useState<LocalConsent>(loadStoredConsent);

  useEffect(() => {
    if (!persisted) return;
    writeStorageJson(KEY_CHARS, characters);
    writeStorageJson(KEY_THREADS, threads);
    writeStorageJson(KEY_ACTIVE_ID, activeId);
    writeStorageJson(KEY_CONSENT, consent);
  }, [persisted, characters, threads, activeId, consent]);

  const setActiveId = useCallback((id: string) => {
    setPersisted(true);
    setActiveIdState(id);
  }, []);

  const activeCharacter = useMemo(
    () => characters.find((c) => c.id === activeId) ?? characters[0],
    [characters, activeId],
  );

  const saveProvider = useCallback((next: LocalProviderConfig) => {
    setPersisted(true);
    setProviderState(next);
    persistStoredProvider(next);
  }, []);

  const acceptConsent = useCallback(() => {
    setPersisted(true);
    setConsentState({
      accepted: true,
      acceptedAt: new Date().toISOString(),
      ageConfirmed18Plus: true,
      aiDisclosureConfirmed: true,
    });
  }, []);

  const createCharacter = useCallback(
    (input: Omit<LocalCharacter, "id" | "createdAt">) => {
      setPersisted(true);
      const id = `char-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
      const created: LocalCharacter = {
        ...input,
        id,
        createdAt: new Date().toISOString(),
      };
      setCharacters((prev) => [created, ...prev]);
      if (created.greeting.trim()) {
        setThreads((prev) => ({
          ...prev,
          [id]: [
            {
              id: `greet-${id}`,
              role: "assistant",
              content: created.greeting,
              createdAt: created.createdAt,
            },
          ],
        }));
      }
      setActiveIdState(id);
      return created;
    },
    [],
  );

  const updateCharacter = useCallback((updated: LocalCharacter) => {
    setPersisted(true);
    setCharacters((prev) =>
      prev.map((item) => (item.id === updated.id ? updated : item)),
    );
  }, []);

  const deleteCharacter = useCallback((id: string) => {
    setPersisted(true);
    let resetToStarter = false;
    setCharacters((prev) => {
      const remaining = prev.filter((item) => item.id !== id);
      resetToStarter = remaining.length === 0;
      const next = resetToStarter ? STARTER_CHARACTERS : remaining;
      setActiveIdState((curr) => (curr === id ? next[0].id : curr));
      return next;
    });
    setThreads((prev) => {
      const copy = { ...prev };
      delete copy[id];
      return resetToStarter ? buildInitialThreads(STARTER_CHARACTERS, {}) : copy;
    });
  }, []);

  const setThreadMessages = useCallback(
    (charId: string, updater: (prev: LocalMessage[]) => LocalMessage[]) => {
      setPersisted(true);
      setThreads((prev) => ({
        ...prev,
        [charId]: updater(prev[charId] ?? []),
      }));
    },
    [],
  );

  const clearThread = useCallback((char: LocalCharacter) => {
    setPersisted(true);
    setThreads((prev) => ({
      ...prev,
      [char.id]: char.greeting.trim()
        ? [
            {
              id: `greet-${Date.now()}`,
              role: "assistant",
              content: char.greeting,
              createdAt: new Date().toISOString(),
            },
          ]
        : [],
    }));
  }, []);

  const importWorkspaceJson = useCallback(
    (raw: string): string => {
      const normalized = normalizeImportedWorkspace(raw);
      setPersisted(true);
      setCharacters(normalized.characters);
      setThreads(normalized.threads);
      setActiveIdState(normalized.characters[0].id);
      if (normalized.provider?.kind) {
        const sameKind = normalized.provider.kind === provider.kind;
        saveProvider({
          ...provider,
          ...normalized.provider,
          apiKey:
            normalized.provider.apiKey ?? (sameKind ? provider.apiKey : ""),
        });
      }
      return t("localChat.banners.imported_note", {
        count: normalized.characters.length,
      });
    },
    [provider, saveProvider, t],
  );

  const wipeAllData = useCallback(() => {
    setPersisted(false);
    clearAllBrowserUwUChatData();
    setCharacters(STARTER_CHARACTERS);
    setThreads(buildInitialThreads(STARTER_CHARACTERS, {}));
    setActiveIdState(STARTER_CHARACTERS[0].id);
    setProviderState(DEFAULT_PROVIDER);
    setConsentState(DEFAULT_CONSENT);
  }, []);

  return {
    characters,
    threads,
    activeCharacter,
    activeMessages: threads[activeCharacter?.id ?? ""] ?? [],
    setActiveId,
    provider,
    saveProvider,
    consent,
    acceptConsent,
    createCharacter,
    updateCharacter,
    deleteCharacter,
    setThreadMessages,
    clearThread,
    exportJson: exportBrowserWorkspaceJson,
    importWorkspaceJson,
    wipeAllData,
  };
}
