import { useCallback, useEffect, useMemo, useState } from "react";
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
  loadStoredConsent,
  loadStoredProvider,
  persistStoredProvider,
  readStorageJson,
  writeStorageJson,
} from "../local_workspace/storage";
import type {
  LocalCharacter,
  LocalConsent,
  LocalMessage,
  LocalProviderConfig,
  LocalWorkspaceBackup,
} from "../local_workspace/types";

export {
  clearAllBrowserUwUChatData,
  estimateBrowserUwUChatBytes,
  exportBrowserWorkspaceJson,
};

export function useLocalWorkspace() {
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
  const [activeId, setActiveId] = useState<string>(
    () => readStorageJson<string>(KEY_ACTIVE_ID, "") || STARTER_CHARACTERS[0].id,
  );
  const [provider, setProviderState] =
    useState<LocalProviderConfig>(loadStoredProvider);
  const [consent, setConsentState] = useState<LocalConsent>(loadStoredConsent);

  useEffect(() => writeStorageJson(KEY_CHARS, characters), [characters]);
  useEffect(() => writeStorageJson(KEY_THREADS, threads), [threads]);
  useEffect(() => writeStorageJson(KEY_ACTIVE_ID, activeId), [activeId]);
  useEffect(() => writeStorageJson(KEY_CONSENT, consent), [consent]);

  const activeCharacter = useMemo(
    () => characters.find((c) => c.id === activeId) ?? characters[0],
    [characters, activeId],
  );

  const saveProvider = useCallback((next: LocalProviderConfig) => {
    setProviderState(next);
    persistStoredProvider(next);
  }, []);

  const acceptConsent = useCallback(() => {
    setConsentState({
      accepted: true,
      acceptedAt: new Date().toISOString(),
      ageConfirmed18Plus: true,
      aiDisclosureConfirmed: true,
    });
  }, []);

  const createCharacter = useCallback(
    (input: Omit<LocalCharacter, "id" | "createdAt">) => {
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
      setActiveId(id);
      return created;
    },
    [],
  );

  const updateCharacter = useCallback((updated: LocalCharacter) => {
    setCharacters((prev) =>
      prev.map((item) => (item.id === updated.id ? updated : item)),
    );
  }, []);

  const deleteCharacter = useCallback((id: string) => {
    setCharacters((prev) => {
      const remaining = prev.filter((item) => item.id !== id);
      const next = remaining.length > 0 ? remaining : STARTER_CHARACTERS;
      setActiveId((curr) => (curr === id ? next[0].id : curr));
      return next;
    });
    setThreads((prev) => {
      const copy = { ...prev };
      delete copy[id];
      return copy;
    });
  }, []);

  const setThreadMessages = useCallback(
    (charId: string, updater: (prev: LocalMessage[]) => LocalMessage[]) => {
      setThreads((prev) => ({
        ...prev,
        [charId]: updater(prev[charId] ?? []),
      }));
    },
    [],
  );

  const clearThread = useCallback((char: LocalCharacter) => {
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
      const parsed = JSON.parse(raw) as Partial<LocalWorkspaceBackup>;
      if (!Array.isArray(parsed.characters) || !parsed.characters.length) {
        throw new Error("Backup file does not contain any UwUChat characters.");
      }
      setCharacters(parsed.characters);
      setThreads(
        buildInitialThreads(
          parsed.characters,
          (parsed.threads as Record<string, LocalMessage[]>) ?? {},
        ),
      );
      setActiveId(parsed.characters[0].id);
      if (parsed.provider?.kind) {
        saveProvider({
          ...provider,
          ...parsed.provider,
          apiKey: parsed.provider.apiKey ?? provider.apiKey,
        });
      }
      return `Imported ${parsed.characters.length} character(s).`;
    },
    [provider, saveProvider],
  );

  const wipeAllData = useCallback(() => {
    clearAllBrowserUwUChatData();
    setCharacters(STARTER_CHARACTERS);
    setThreads(buildInitialThreads(STARTER_CHARACTERS, {}));
    setActiveId(STARTER_CHARACTERS[0].id);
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
