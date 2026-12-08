import { useCallback, useEffect, useRef, useState } from "react";
import { onLocalSignal } from "../local_workspace/localSync";
import type {
  LocalCharacter,
  LocalMessage,
} from "../local_workspace/types";
import {
  loadWorkspaceFromIDB,
  saveWorkspaceToIDB,
} from "../local_workspace/workspaceStore";

interface LoadedWorkspace {
  characters: LocalCharacter[];
  threads: Record<string, LocalMessage[]>;
  branches: Record<string, string | null>;
}

export function useLocalPersistence(
  ready: boolean,
  persisted: boolean,
  characters: LocalCharacter[],
  threads: Record<string, LocalMessage[]>,
  branches: Record<string, string | null>,
  onExternalWipe: () => void,
  onExternalWrite: (loaded: LoadedWorkspace) => void,
) {
  const [storageError, setStorageError] = useState<string | null>(null);
  const lastSaved = useRef("");
  const saveEpoch = useRef(0);

  useEffect(() => {
    if (!ready || !persisted) return;
    const snap = JSON.stringify({ characters, threads, branches });
    if (snap === lastSaved.current) return;
    const epoch = saveEpoch.current;
    saveWorkspaceToIDB(characters, threads, branches)
      .then(() => {
        if (saveEpoch.current === epoch) {
          lastSaved.current = snap;
          setStorageError(null);
        }
      })
      .catch(() => {
        if (saveEpoch.current === epoch) setStorageError("save-failed");
      });
  }, [ready, persisted, characters, threads, branches]);

  useEffect(() => {
    if (!ready) return;
    return onLocalSignal((signal) => {
      if (signal === "uwuchat-wipe") {
        saveEpoch.current += 1;
        lastSaved.current = "";
        onExternalWipe();
      } else {
        loadWorkspaceFromIDB()
          .then((loaded) => {
            saveEpoch.current += 1;
            lastSaved.current = JSON.stringify({
              characters: loaded.characters,
              threads: loaded.threads,
              branches: loaded.branches,
            });
            setStorageError(null);
            onExternalWrite(loaded);
          })
          .catch(() => {
            setStorageError("load-failed");
          });
      }
    });
  }, [ready, onExternalWipe, onExternalWrite]);

  const retrySave = useCallback(() => {
    const snap = JSON.stringify({ characters, threads, branches });
    saveWorkspaceToIDB(characters, threads, branches)
      .then(() => {
        lastSaved.current = snap;
        setStorageError(null);
      })
      .catch(() => setStorageError("save-failed"));
  }, [characters, threads, branches]);

  const noteLocalWipe = useCallback(() => {
    saveEpoch.current += 1;
    lastSaved.current = "";
  }, []);

  return { storageError, retrySave, noteLocalWipe };
}
