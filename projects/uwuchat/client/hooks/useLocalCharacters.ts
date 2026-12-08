import { useCallback, useMemo, useState } from "react";
import { STARTER_CHARACTERS } from "../local_workspace/defaults";
import {
  KEY_ACTIVE_ID,
  buildInitialThreads,
  writeStorageJson,
} from "../local_workspace/storage";
import { uuidv4 } from "../local_workspace/uuid";
import type {
  LocalCharacter,
  LocalMessage,
} from "../local_workspace/types";

export function useLocalCharacters(
  markDirty: () => void,
  seedThread: (char: LocalCharacter) => void,
  dropThreads: (id: string) => void,
  resetThreads: (next: Record<string, LocalMessage[]>) => void,
) {
  const [characters, setCharacters] = useState<LocalCharacter[]>(
    STARTER_CHARACTERS,
  );
  const [activeId, setActiveIdState] = useState<string>(
    STARTER_CHARACTERS[0].id,
  );

  const setActiveId = useCallback((id: string) => {
    markDirty();
    setActiveIdState(id);
    writeStorageJson(KEY_ACTIVE_ID, id);
  }, [markDirty]);

  const adoptCharacters = useCallback(
    (next: LocalCharacter[], savedId: string, fallbackId: string) => {
      setCharacters(next);
      setActiveIdState(next.some((c) => c.id === savedId) ? savedId : fallbackId);
    },
    [],
  );

  const resetCharacters = useCallback(() => {
    setCharacters(STARTER_CHARACTERS);
    setActiveIdState(STARTER_CHARACTERS[0].id);
  }, []);

  const activeCharacter = useMemo(
    () => characters.find((c) => c.id === activeId) ?? characters[0],
    [characters, activeId],
  );

  const createCharacter = useCallback(
    (input: Omit<LocalCharacter, "id" | "createdAt">) => {
      markDirty();
      const created: LocalCharacter = {
        ...input,
        id: `char-${uuidv4()}`,
        createdAt: new Date().toISOString(),
      };
      setCharacters((prev) => [created, ...prev]);
      seedThread(created);
      setActiveIdState(created.id);
      writeStorageJson(KEY_ACTIVE_ID, created.id);
      return created;
    },
    [markDirty, seedThread],
  );

  const updateCharacter = useCallback(
    (updated: LocalCharacter) => {
      markDirty();
      setCharacters((prev) =>
        prev.map((item) => (item.id === updated.id ? updated : item)),
      );
    },
    [markDirty],
  );

  const deleteCharacter = useCallback(
    (id: string) => {
      markDirty();
      let resetToStarter = false;
      setCharacters((prev) => {
        const remaining = prev.filter((item) => item.id !== id);
        resetToStarter = remaining.length === 0;
        const next = resetToStarter ? STARTER_CHARACTERS : remaining;
        setActiveIdState((curr) => {
          const resolved = curr === id ? next[0].id : curr;
          writeStorageJson(KEY_ACTIVE_ID, resolved);
          return resolved;
        });
        return next;
      });
      if (resetToStarter) {
        resetThreads(buildInitialThreads(STARTER_CHARACTERS, {}));
      } else {
        dropThreads(id);
      }
    },
    [markDirty, dropThreads, resetThreads],
  );

  return {
    characters,
    activeCharacter,
    setActiveId,
    adoptCharacters,
    resetCharacters,
    createCharacter,
    updateCharacter,
    deleteCharacter,
  };
}
