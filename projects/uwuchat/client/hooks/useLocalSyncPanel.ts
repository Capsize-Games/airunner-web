import { useCallback, useEffect, useMemo, useState } from "react";
import { chatToPortable } from "../local_workspace/characterAdapter";
import { onLocalSignal } from "../local_workspace/localSync";
import {
  LOCAL_NODE_DEFAULT,
  completePairingOnNode,
  pullBundleFromNode,
  pushBundleToNode,
  revokeDevice,
  type PairedDevice,
} from "../local_workspace/pairing";
import { readStorageJson, writeStorageJson } from "../local_workspace/storage";
import { PREFIX_SYNC } from "../local_workspace/storageKeys";
import { mergeSyncBundles } from "../local_workspace/sync";
import { encryptBundle } from "../local_workspace/syncCrypto";
import type { LocalCharacter, LocalMessage } from "../local_workspace/types";
import { loadSyncOptIn, saveSyncOptIn } from "../local_workspace/workspaceStore";
import {
  buildConflictItems,
  buildSyncBundle,
  countPendingSince,
  decodeSyncPayload,
  findActiveToken,
  toLocalCharacter,
  type PairingStore,
  type SyncConflictItem,
  type SyncMetaStore,
} from "./syncPanelHelpers";

const KEY_SYNC_META = `${PREFIX_SYNC}meta`;
const KEY_SYNC_PAIR = `${PREFIX_SYNC}pairing`;

export function useLocalSyncPanel(params: {
  characters: LocalCharacter[];
  threads: Record<string, LocalMessage[]>;
  activeCharacter: LocalCharacter | undefined;
  updateCharacter: (next: LocalCharacter) => void;
  importWorkspaceJson: (raw: string) => Promise<string>;
  onStatusNote: (msg: string) => void;
}) {
  const {
    characters, threads, activeCharacter,
    updateCharacter, importWorkspaceJson, onStatusNote,
  } = params;

  const [enabled, setEnabled] = useState<boolean>(loadSyncOptIn);
  const [meta, setMeta] = useState<SyncMetaStore>(() =>
    readStorageJson<SyncMetaStore>(KEY_SYNC_META, { lastSyncedAt: "", tombstones: [] }),
  );
  const [pairing, setPairing] = useState<PairingStore>(() =>
    readStorageJson<PairingStore>(KEY_SYNC_PAIR, {
      nodeOrigin: LOCAL_NODE_DEFAULT,
      devices: [],
      tokens: {},
    }),
  );
  const [conflicts, setConflicts] = useState<SyncConflictItem[]>([]);
  const [busy, setBusy] = useState(false);

  useEffect(
    () =>
      onLocalSignal((sig) => {
        if (sig === "uwuchat-wipe") {
          setEnabled(false);
          setMeta({ lastSyncedAt: "", tombstones: [] });
          setPairing({ nodeOrigin: LOCAL_NODE_DEFAULT, devices: [], tokens: {} });
          setConflicts([]);
        }
      }),
    [],
  );

  const persistMeta = useCallback((next: SyncMetaStore) => {
    setMeta(next);
    writeStorageJson(KEY_SYNC_META, next);
  }, []);

  const persistPairing = useCallback((next: PairingStore) => {
    setPairing(next);
    writeStorageJson(KEY_SYNC_PAIR, next);
  }, []);

  const enableSync = useCallback(() => {
    saveSyncOptIn(true);
    setEnabled(true);
    persistMeta({ ...meta, lastSyncedAt: meta.lastSyncedAt || "" });
  }, [meta, persistMeta]);

  const pendingCount = useMemo(
    () => countPendingSince(enabled, meta.lastSyncedAt, characters, threads),
    [characters, enabled, meta.lastSyncedAt, threads],
  );

  const exportEncryptedSync = useCallback(
    async (passphrase: string): Promise<string> => {
      setBusy(true);
      try {
        const bundle = await buildSyncBundle({ characters, threads, tombstones: meta.tombstones });
        const env = await encryptBundle(JSON.stringify(bundle), passphrase);
        persistMeta({ ...meta, lastSyncedAt: new Date().toISOString() });
        return env;
      } finally {
        setBusy(false);
      }
    },
    [characters, meta, persistMeta, threads],
  );

  const importAndMergeSync = useCallback(
    async (raw: string, passphrase: string) => {
      setBusy(true);
      try {
        const local = await buildSyncBundle({ characters, threads, tombstones: meta.tombstones });
        const incoming = await decodeSyncPayload(raw, passphrase);
        const merged = mergeSyncBundles(local, incoming);
        if (merged.characters.length > 0) {
          await importWorkspaceJson(
            JSON.stringify({
              schemaVersion: 2,
              exportedAt: new Date().toISOString(),
              characters: merged.characters,
              threads: merged.threads,
              memories: merged.memories,
              summaries: merged.summaries,
            }),
          );
        }
        const items = buildConflictItems(local, incoming, merged);
        setConflicts((prev) => {
          const map = new Map(prev.map((c) => [c.id, c]));
          for (const item of items) map.set(item.id, item);
          return [...map.values()];
        });
        persistMeta({ lastSyncedAt: new Date().toISOString(), tombstones: merged.tombstones });
        onStatusNote(`Merged ${merged.applied} change(s) (${items.length} conflict(s)).`);
      } finally {
        setBusy(false);
      }
    },
    [characters, importWorkspaceJson, meta.tombstones, onStatusNote, persistMeta, threads],
  );

  const resolveConflict = useCallback(
    (characterId: string, choice: "mine" | "theirs") => {
      const target = conflicts.find((c) => c.id === characterId);
      if (!target) return;
      const base = characters.find((c) => c.id === characterId);
      updateCharacter(toLocalCharacter(choice === "mine" ? target.mine : target.theirs, base));
      setConflicts((prev) => prev.filter((c) => c.id !== characterId));
    },
    [characters, conflicts, updateCharacter],
  );

  const exportPortableCharacter = useCallback(
    () => (activeCharacter ? JSON.stringify(chatToPortable(activeCharacter), null, 2) : null),
    [activeCharacter],
  );

  const activeDeviceToken = useMemo(() => findActiveToken(pairing), [pairing]);

  const pairLocalNode = useCallback(
    async (code: string) => {
      setBusy(true);
      try {
        const res = await completePairingOnNode(pairing.nodeOrigin, code, "Browser");
        const device: PairedDevice = {
          id: res.deviceId, label: "Browser", pairedAt: res.pairedAt, revoked: false,
        };
        persistPairing({
          ...pairing,
          devices: [...pairing.devices, device],
          tokens: { ...pairing.tokens, [res.deviceId]: res.deviceToken },
        });
      } finally {
        setBusy(false);
      }
    },
    [pairing, persistPairing],
  );

  const pushToPairedNode = useCallback(
    async (passphrase: string) => {
      setBusy(true);
      try {
        const bundle = await buildSyncBundle({ characters, threads, tombstones: meta.tombstones });
        const raw = JSON.stringify(bundle);
        const payload = passphrase ? await encryptBundle(raw, passphrase) : raw;
        await pushBundleToNode(pairing.nodeOrigin, activeDeviceToken, payload);
        persistMeta({ ...meta, lastSyncedAt: new Date().toISOString() });
      } finally {
        setBusy(false);
      }
    },
    [activeDeviceToken, characters, meta, pairing.nodeOrigin, persistMeta, threads],
  );

  const pullFromPairedNode = useCallback(
    async (passphrase: string) => {
      setBusy(true);
      try {
        const res = await pullBundleFromNode(pairing.nodeOrigin, activeDeviceToken);
        if (res.payload) await importAndMergeSync(res.payload, passphrase);
      } finally {
        setBusy(false);
      }
    },
    [activeDeviceToken, importAndMergeSync, pairing.nodeOrigin],
  );

  const revokePairedDevice = useCallback(
    (id: string) => {
      const tokens = { ...pairing.tokens };
      delete tokens[id];
      persistPairing({ ...pairing, devices: revokeDevice(pairing.devices, id), tokens });
    },
    [pairing, persistPairing],
  );

  return {
    enabled, enableSync, lastSyncedAt: meta.lastSyncedAt, pendingCount, conflicts, busy,
    exportEncryptedSync, importAndMergeSync, resolveConflict, exportPortableCharacter,
    nodeOrigin: pairing.nodeOrigin,
    setNodeOrigin: (origin: string) => persistPairing({ ...pairing, nodeOrigin: origin }),
    devices: pairing.devices, hasPairedNode: Boolean(activeDeviceToken),
    pairLocalNode, pushToPairedNode, pullFromPairedNode, revokePairedDevice,
  };
}
