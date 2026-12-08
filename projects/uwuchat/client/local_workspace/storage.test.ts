// @vitest-environment jsdom
import "fake-indexeddb/auto";
import { beforeEach, describe, expect, it } from "vitest";
import {
  clearAllBrowserUwUChatData,
  estimateAttachmentsBytes,
  estimateBrowserUwUChatBytes,
  exportBrowserWorkspaceJson,
  loadSearchEndpoint,
  loadSyncOptIn,
  loadTheme,
  loadWorkspaceFromIDB,
  migrateLegacyToIDB,
  readThreadMeta,
  saveSearchEndpoint,
  saveSyncOptIn,
  saveTheme,
  saveWorkspaceToIDB,
} from "./workspaceStore";
import { getAllRecords, localDbExists, saveAttachmentBlob } from "./idb";
import type { LocalCharacter, StoredMessage } from "./types";

const LEGACY_CHAR = {
  id: "char-legacy-9",
  name: "Nova",
  tagline: "Old friend",
  systemPrompt: "Be Nova.",
  greeting: "Hey, remember me?",
  accent: "#38bdf8",
  temperature: 0.7,
  createdAt: "2026-11-01T00:00:00.000Z",
};

function seedLegacy(): void {
  window.localStorage.setItem(
    "uwuchat_local_v1_characters",
    JSON.stringify([LEGACY_CHAR]),
  );
  window.localStorage.setItem(
    "uwuchat_local_v1_threads",
    JSON.stringify({
      "char-legacy-9": [
        {
          id: "usr-7",
          role: "user",
          content: "hello old friend",
          createdAt: "2026-11-02T00:00:00.000Z",
        },
        {
          id: "greet-char-legacy-9",
          role: "assistant",
          content: "Hey, remember me?",
          createdAt: "2026-11-01T00:00:00.000Z",
        },
      ],
    }),
  );
}

describe("storage migration (happy)", () => {
  beforeEach(async () => {
    window.localStorage.clear();
    window.sessionStorage.clear();
    await clearAllBrowserUwUChatData();
  });

  it("imports every legacy character/message exactly once", async () => {
    seedLegacy();
    expect(await migrateLegacyToIDB()).toBe(true);
    const chars = await getAllRecords<LocalCharacter>("characters");
    expect(chars.map((c) => c.id)).toEqual(["char-legacy-9"]);
    const msgs = await getAllRecords<StoredMessage>("messages");
    expect(msgs.map((m) => m.id).sort()).toEqual([
      "greet-char-legacy-9",
      "usr-7",
    ]);
    expect(msgs[0].parts).toBeDefined();
  });

  it("is idempotent: re-running migration is a no-op", async () => {
    seedLegacy();
    await migrateLegacyToIDB();
    seedLegacy();
    expect(await migrateLegacyToIDB()).toBe(false);
    const msgs = await getAllRecords<StoredMessage>("messages");
    expect(msgs).toHaveLength(2);
  });

  it("leaves no message bodies or character lists in localStorage", async () => {
    seedLegacy();
    await migrateLegacyToIDB();
    expect(
      window.localStorage.getItem("uwuchat_local_v1_characters"),
    ).toBeNull();
    expect(window.localStorage.getItem("uwuchat_local_v1_threads")).toBeNull();
  });

  it("exports schemaVersion 2 and imports v1 fixtures", async () => {
    seedLegacy();
    await migrateLegacyToIDB();
    const json = await exportBrowserWorkspaceJson(false);
    const parsed = JSON.parse(json) as { schemaVersion: number };
    expect(parsed.schemaVersion).toBe(2);
    expect(json).not.toContain("sk-or-v1");
  });
});

describe("storage wipe (happy + sad)", () => {
  beforeEach(async () => {
    window.localStorage.clear();
    window.sessionStorage.clear();
    await clearAllBrowserUwUChatData();
  });

  it("deletes IDB + localStorage + sessionStorage, leaving zero data", async () => {
    seedLegacy();
    await migrateLegacyToIDB();
    const before = await estimateBrowserUwUChatBytes();
    expect(before.messageCount).toBe(2);
    await clearAllBrowserUwUChatData();
    const after = await estimateBrowserUwUChatBytes();
    expect(after).toEqual({ bytes: 0, characterCount: 0, messageCount: 0 });
    expect(window.localStorage.length).toBe(0);
    expect(window.sessionStorage.length).toBe(0);
    expect(await getAllRecords("messages")).toEqual([]);
  });

  it("reports zeros when storage is unavailable", async () => {
    const est = await estimateBrowserUwUChatBytes();
    expect(est.characterCount).toBe(0);
    expect(est.messageCount).toBe(0);
  });

  it("prunes deleted characters and threads atomically on save (no resurrection)", async () => {
    const c1: LocalCharacter = { ...LEGACY_CHAR };
    const c2: LocalCharacter = { ...LEGACY_CHAR, id: "char-2", name: "Two" };
    await saveWorkspaceToIDB([c1, c2], { "char-legacy-9": [], "char-2": [] }, {
      "char-legacy-9": "b1",
      "char-2": "b2",
    });
    await saveWorkspaceToIDB([c1], { "char-legacy-9": [] }, { "char-legacy-9": "b1" });
    const loaded = await loadWorkspaceFromIDB();
    expect(loaded.characters.map((c) => c.id)).toEqual(["char-legacy-9"]);
    expect(await readThreadMeta("char-2")).toBeUndefined();
  });

  it("wipes every uwuchat_local* key and leaves zero IDB database after refresh", async () => {
    seedLegacy();
    await migrateLegacyToIDB();
    window.localStorage.setItem("uwuchat_local_v1_persona", '{"displayName":"A"}');
    window.localStorage.setItem("uwuchat_local_v1_search", "https://search.example");
    window.localStorage.setItem("uwuchat_local_v1_sync_optin", "1");
    window.localStorage.setItem("uwuchat_local_theme", "light");
    window.localStorage.setItem("uwuchat_local_v1_summarizer_backoff", "123");
    window.localStorage.setItem("uwuchat_local_v1_signal", "{}");
    window.localStorage.setItem("uwuchat_local_v1_draft_char-1", "hi");
    window.localStorage.setItem("uwuchat_local_v1_sync_state", "1");

    await clearAllBrowserUwUChatData();
    expect(window.localStorage.length).toBe(0);
    expect(await estimateBrowserUwUChatBytes()).toEqual({
      bytes: 0,
      characterCount: 0,
      messageCount: 0,
    });
    expect(await localDbExists()).toBe(false);
  });

  it("exports attachments as base64 only when includeImages is true and estimates bytes", async () => {
    seedLegacy();
    await migrateLegacyToIDB();
    const bytes = new Uint8Array([10, 20, 30, 40]);
    await saveAttachmentBlob("att-exp", new Blob([bytes], { type: "image/png" }), {
      name: "img.png",
      mime: "image/png",
      size: 4,
      characterId: "char-legacy-9",
    });
    expect(await estimateAttachmentsBytes()).toBe(4);
    const withoutImgs = JSON.parse(await exportBrowserWorkspaceJson(false, false)) as {
      attachments?: unknown[];
    };
    expect(withoutImgs.attachments).toBeUndefined();
    const withImgs = JSON.parse(await exportBrowserWorkspaceJson(false, true)) as {
      attachments?: Array<{ id: string; base64: string }>;
    };
    expect(withImgs.attachments).toHaveLength(1);
    expect(withImgs.attachments?.[0].id).toBe("att-exp");
    expect(withImgs.attachments?.[0].base64).toBeTruthy();
  });

  it("persists and clears settings via workspaceStore helpers", () => {
    saveSearchEndpoint("https://searx.local/search");
    expect(loadSearchEndpoint()).toBe("https://searx.local/search");
    saveSearchEndpoint("");
    expect(loadSearchEndpoint()).toBe("");
    saveSyncOptIn(true);
    expect(loadSyncOptIn()).toBe(true);
    saveSyncOptIn(false);
    expect(loadSyncOptIn()).toBe(false);
    saveTheme("light");
    expect(loadTheme()).toBe("light");
  });
});
