// @vitest-environment jsdom
import "fake-indexeddb/auto";
import { webcrypto } from "node:crypto";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import "../../i18n";
import i18n from "../../i18n";
import { useLocalSyncPanel } from "../../hooks/useLocalSyncPanel";
import { encryptBundle } from "../../local_workspace/syncCrypto";
import type { LocalCharacter, LocalMessage } from "../../local_workspace/types";
import { clearAllBrowserUwUChatData } from "../../local_workspace/workspaceStore";
import SyncStatusPanel from "./SyncStatusPanel";

function Harness(props: {
  initialChars: LocalCharacter[];
  initialThreads: Record<string, LocalMessage[]>;
  onUpdateChar: (c: LocalCharacter) => void;
  onImportWs: (raw: string) => Promise<string>;
}) {
  const sync = useLocalSyncPanel({
    characters: props.initialChars,
    threads: props.initialThreads,
    activeCharacter: props.initialChars[0],
    updateCharacter: props.onUpdateChar,
    importWorkspaceJson: props.onImportWs,
    onStatusNote: vi.fn(),
  });
  return (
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
  );
}

describe("SyncStatusPanel + useLocalSyncPanel (Stage 2 #22)", () => {
  beforeAll(() => {
    if (!globalThis.crypto?.subtle) {
      (globalThis as Record<string, unknown>).crypto = webcrypto as unknown as Crypto;
    }
  });

  beforeEach(async () => {
    window.localStorage.clear();
    await clearAllBrowserUwUChatData();
    await i18n.changeLanguage("en");
    URL.createObjectURL = vi.fn(() => "blob:sync-url");
    URL.revokeObjectURL = vi.fn();
    HTMLAnchorElement.prototype.click = vi.fn();
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("happy: enables sync, merges encrypted Sync v2 bundle, surfaces and resolves conflicts", async () => {
    const user = userEvent.setup();
    const mine: LocalCharacter = {
      id: "char-1",
      name: "Nova",
      tagline: "Mine",
      systemPrompt: "Mine prompt",
      greeting: "Hi",
      accent: "#38bdf8",
      temperature: 0.7,
      createdAt: "2026-12-08T00:00:00.000Z",
      updatedAt: "2026-12-08T01:00:00.000Z",
    };
    const onUpdateChar = vi.fn();
    const onImportWs = vi.fn().mockResolvedValue("Imported");

    render(
      <Harness
        initialChars={[mine]}
        initialThreads={{}}
        onUpdateChar={onUpdateChar}
        onImportWs={onImportWs}
      />,
    );

    expect(screen.getByText(/Sync is off/i)).toBeDefined();
    await user.click(screen.getByRole("button", { name: /Enable sync/i }));
    expect(window.localStorage.getItem("uwuchat_local_v1_sync_optin")).toBe("1");

    await user.click(screen.getByRole("button", { name: /Sync status/i }));
    const passInput = screen.getByLabelText(/Backup passphrase/i);
    await user.type(passInput, "secret-pass");

    const incomingEncrypted = await encryptBundle(
      JSON.stringify({
        format: "uwuchat-local-sync-v2",
        schemaVersion: 2,
        exportedAt: "2026-12-08T02:00:00.000Z",
        revision: "r2",
        characters: [{ ...mine, systemPrompt: "Theirs prompt", updatedAt: "2026-12-08T02:00:00.000Z" }],
        threads: {},
      }),
      "secret-pass",
    );

    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    const file = new File([incomingEncrypted], "backup.json", { type: "application/json" });
    Object.defineProperty(file, "text", { value: async () => incomingEncrypted });
    fireEvent.change(fileInput, { target: { files: [file] } });

    await waitFor(() => expect(onImportWs).toHaveBeenCalledTimes(1));
    expect(await screen.findByText(/Sync conflicts/i)).toBeDefined();
    await user.click(screen.getByRole("button", { name: /Keep mine/i }));
    expect(onUpdateChar).toHaveBeenCalledWith(
      expect.objectContaining({ id: "char-1", systemPrompt: "Mine prompt" }),
    );
  });

  it("sad/bad: rejects wrong passphrase on encrypted import and blocks non-loopback pairing", async () => {
    const user = userEvent.setup();
    const char: LocalCharacter = {
      id: "char-1",
      name: "Nova",
      tagline: "t",
      systemPrompt: "p",
      greeting: "g",
      accent: "#38bdf8",
      temperature: 0.7,
      createdAt: "2026-12-08T00:00:00.000Z",
    };

    render(
      <Harness
        initialChars={[char]}
        initialThreads={{}}
        onUpdateChar={vi.fn()}
        onImportWs={vi.fn().mockResolvedValue("ok")}
      />,
    );

    await user.click(screen.getByRole("button", { name: /Enable sync/i }));
    await user.click(screen.getByRole("button", { name: /Sync status/i }));
    await user.type(screen.getByLabelText(/Backup passphrase/i), "wrong-pass");

    const encrypted = await encryptBundle('{"format":"uwuchat-local-sync-v2","schemaVersion":2,"exportedAt":"2026-12-08T00:00:00Z","revision":"r1","characters":[],"threads":{}}', "right-pass");
    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    const file = new File([encrypted], "enc.json", { type: "application/json" });
    Object.defineProperty(file, "text", { value: async () => encrypted });
    fireEvent.change(fileInput, { target: { files: [file] } });

    expect(await screen.findByRole("alert")).toBeDefined();

    const originInput = screen.getByLabelText("Local node URL");
    await user.clear(originInput);
    await user.type(originInput, "https://evil.example.com");
    await user.type(screen.getByLabelText(/One-time pairing code/i), "ABC123");
    await user.click(screen.getByRole("button", { name: /Pair node/i }));
    expect(await screen.findByText(/pairing\.loopback_only/i)).toBeDefined();
  });

  it("happy: pairs Local Node, pushes, and revokes device", async () => {
    const user = userEvent.setup();
    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            device_id: "dev-1",
            device_token: "tok-1",
            paired_at: "2026-12-08T03:00:00Z",
          }),
          { status: 200 },
        ),
      )
      .mockResolvedValueOnce(new Response("{}", { status: 200 }));

    const char: LocalCharacter = {
      id: "char-1",
      name: "Nova",
      tagline: "t",
      systemPrompt: "p",
      greeting: "g",
      accent: "#38bdf8",
      temperature: 0.7,
      createdAt: "2026-12-08T00:00:00.000Z",
    };

    render(
      <Harness
        initialChars={[char]}
        initialThreads={{}}
        onUpdateChar={vi.fn()}
        onImportWs={vi.fn().mockResolvedValue("ok")}
      />,
    );

    await user.click(screen.getByRole("button", { name: /Enable sync/i }));
    await user.click(screen.getByRole("button", { name: /Sync status/i }));
    await user.type(screen.getByLabelText(/One-time pairing code/i), "XYZ999");
    await user.click(screen.getByRole("button", { name: /Pair node/i }));

    expect(await screen.findByText(/Browser \(dev-1\)/i)).toBeDefined();
    await user.click(screen.getByRole("button", { name: "Push" }));
    await waitFor(() => expect(fetchSpy).toHaveBeenCalledTimes(2));

    await user.click(screen.getByRole("button", { name: /Revoke/i }));
    expect(screen.getByText(/\[revoked\]/i)).toBeDefined();
  });
});
