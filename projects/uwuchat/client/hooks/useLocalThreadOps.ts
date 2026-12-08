import { useCallback, useState } from "react";
import {
  forkDownstream,
  forkFrom,
  truncateAfter,
} from "../local_workspace/messageOps";
import type { LocalCharacter, LocalMessage } from "../local_workspace/types";
import { uuidv4 } from "../local_workspace/uuid";
import { saveThreadMeta } from "../local_workspace/workspaceStore";

function freshGreeting(char: LocalCharacter): LocalMessage {
  return {
    id: `greet-${Date.now()}`,
    role: "assistant",
    parts: [{ kind: "text", text: char.greeting }],
    createdAt: new Date().toISOString(),
  };
}

export function useLocalThreadOps(
  markDirty: () => void,
  emptyError: string,
  onStorageError?: (code: string | null) => void,
) {
  const [threads, setThreads] = useState<Record<string, LocalMessage[]>>({});
  const [branches, setBranches] = useState<Record<string, string | null>>({});

  const setThreadMessages = useCallback(
    (charId: string, updater: (prev: LocalMessage[]) => LocalMessage[]) => {
      markDirty();
      setThreads((prev) => ({
        ...prev,
        [charId]: updater(prev[charId] ?? []),
      }));
    },
    [markDirty],
  );

  const appendMessage = useCallback(
    (charId: string, msg: LocalMessage) => {
      markDirty();
      setThreads((prev) => ({
        ...prev,
        [charId]: [...(prev[charId] ?? []), msg],
      }));
    },
    [markDirty],
  );

  const updateMessage = useCallback(
    (
      charId: string,
      msgId: string,
      updater: (msg: LocalMessage) => LocalMessage,
    ) => {
      markDirty();
      setThreads((prev) => ({
        ...prev,
        [charId]: (prev[charId] ?? []).map((m) =>
          m.id === msgId ? updater(m) : m,
        ),
      }));
    },
    [markDirty],
  );

  const replaceThreads = useCallback(
    (
      next: Record<string, LocalMessage[]>,
      nextBranches?: Record<string, string | null>,
    ) => {
      markDirty();
      setThreads(next);
      setBranches(nextBranches ?? {});
    },
    [markDirty],
  );

  const adoptThreads = useCallback(
    (
      next: Record<string, LocalMessage[]>,
      nextBranches: Record<string, string | null>,
    ) => {
      setThreads(next);
      setBranches(nextBranches);
    },
    [],
  );

  const seedThread = useCallback(
    (char: LocalCharacter) => {
      markDirty();
      if (char.greeting.trim()) {
        setThreads((prev) => ({ ...prev, [char.id]: [freshGreeting(char)] }));
      }
    },
    [markDirty],
  );

  const dropCharacter = useCallback(
    (id: string) => {
      markDirty();
      setThreads((prev) => {
        const copy = { ...prev };
        delete copy[id];
        return copy;
      });
      setBranches((prev) => {
        const copy = { ...prev };
        delete copy[id];
        return copy;
      });
    },
    [markDirty],
  );

  const resetThreads = useCallback(() => {
    setThreads({});
    setBranches({});
  }, []);

  const clearThread = useCallback(
    (char: LocalCharacter) => {
      markDirty();
      setThreads((prev) => ({
        ...prev,
        [char.id]: char.greeting.trim() ? [freshGreeting(char)] : [],
      }));
      setBranches((prev) => ({ ...prev, [char.id]: null }));
    },
    [markDirty],
  );

  const setActiveBranch = useCallback(
    (charId: string, branchId: string | null) => {
      markDirty();
      setBranches((prev) => ({ ...prev, [charId]: branchId }));
      saveThreadMeta(charId, branchId)
        .then(() => onStorageError?.(null))
        .catch(() => onStorageError?.("save-failed"));
    },
    [markDirty, onStorageError],
  );

  const editMessage = useCallback(
    (charId: string, msgId: string, newText: string) => {
      if (!newText.trim()) throw new Error(emptyError);
      markDirty();
      const forkId = uuidv4();
      setThreads((prev) => {
        const list = prev[charId] ?? [];
        const anchor = list.find((m) => m.id === msgId);
        if (!anchor || anchor.deletedAt) return prev;
        const now = new Date().toISOString();
        return {
          ...prev,
          [charId]: forkDownstream(list, msgId, forkId).map((m) => {
            if (m.id !== msgId) return m;
            const text = newText.trim();
            const parts = m.parts.some((p) => p.kind === "text")
              ? m.parts.map((p) => (p.kind === "text" ? { ...p, text } : p))
              : [{ kind: "text" as const, text }, ...m.parts];
            return { ...m, parts, editedAt: now, updatedAt: now };
          }),
        };
      });
      return forkId;
    },
    [emptyError, markDirty],
  );

  const deleteMessage = useCallback(
    (char: LocalCharacter, msgId: string) => {
      markDirty();
      const now = new Date().toISOString();
      setThreads((prev) => {
        const list = prev[char.id] ?? [];
        const active = list.filter((m) => !m.deletedAt);
        if (
          msgId.startsWith("greet-") &&
          active.length === 1 &&
          active[0].id === msgId
        ) {
          return {
            ...prev,
            [char.id]: char.greeting.trim() ? [freshGreeting(char)] : [],
          };
        }
        return {
          ...prev,
          [char.id]: list.map((m) =>
            m.id === msgId ? { ...m, deletedAt: now, updatedAt: now } : m,
          ),
        };
      });
    },
    [markDirty],
  );

  const truncateThreadAfter = useCallback(
    (charId: string, msgId: string) => {
      markDirty();
      setThreads((prev) => ({
        ...prev,
        [charId]: truncateAfter(prev[charId] ?? [], msgId),
      }));
    },
    [markDirty],
  );

  const regenerateFrom = useCallback(
    (charId: string, msgId: string) => {
      markDirty();
      const forkId = uuidv4();
      setThreads((prev) => ({
        ...prev,
        [charId]: forkFrom(prev[charId] ?? [], msgId, forkId),
      }));
      return forkId;
    },
    [markDirty],
  );

  return {
    threads,
    branches,
    setThreadMessages,
    appendMessage,
    updateMessage,
    adoptThreads,
    replaceThreads,
    seedThread,
    dropCharacter,
    resetThreads,
    clearThread,
    setActiveBranch,
    editMessage,
    deleteMessage,
    truncateThreadAfter,
    regenerateFrom,
  };
}
