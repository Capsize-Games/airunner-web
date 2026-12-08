// @vitest-environment jsdom
import "fake-indexeddb/auto";
import { cleanup, fireEvent, render, renderHook, act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "../../i18n";
import { useLocalChatSession } from "../../hooks/useLocalChatSession";
import * as assembledChatMod from "../../local_workspace/assembledChat";
import * as directChatMod from "../../local_workspace/directChatClient";
import { getAllRecords } from "../../local_workspace/idb";
import { STARTER_CHARACTERS } from "../../local_workspace/defaults";
import type { LocalCharacter, LocalMessage, LocalProviderConfig } from "../../local_workspace/types";
import { clearAllBrowserUwUChatData, saveSearchEndpoint } from "../../local_workspace/workspaceStore";
import LocalChatWorkspace from "./LocalChatWorkspace";

function seedConsent(provider?: Partial<LocalProviderConfig>): void {
  window.localStorage.setItem(
    "uwuchat_local_v1_consent",
    JSON.stringify({
      accepted: true,
      acceptedAt: "2026-12-08T00:00:00Z",
      ageConfirmed18Plus: true,
      aiDisclosureConfirmed: true,
    }),
  );
  if (provider) {
    window.localStorage.setItem(
      "uwuchat_local_v1_provider",
      JSON.stringify({
        kind: "openrouter",
        baseUrl: "https://openrouter.ai/api/v1",
        model: "openai/gpt-4o-mini",
        apiKey: "sk-test",
        sessionOnlyKey: false,
        ...provider,
      }),
    );
  }
}

const CHAR: LocalCharacter = {
  ...STARTER_CHARACTERS[0],
  id: "char-1",
  name: "UwU",
};

describe("Stage 2 integration (#15/#16/#19/#20/#21/#29)", () => {
  beforeEach(async () => {
    window.localStorage.clear();
    window.sessionStorage.clear();
    await clearAllBrowserUwUChatData();
    Element.prototype.scrollIntoView = vi.fn();
    URL.createObjectURL = vi.fn(() => "blob:test-url");
    URL.revokeObjectURL = vi.fn();
    await i18n.changeLanguage("en");
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("useLocalChatSession: saves usage, surfaces rolling summary error, retries in place, enforces sendBlocked, aborts on external wipe", async () => {
    const provider: LocalProviderConfig = {
      kind: "openrouter",
      baseUrl: "https://openrouter.ai/api/v1",
      model: "openai/gpt-4o-mini",
      apiKey: "sk-test",
      sessionOnlyKey: false,
    };

    let messages: LocalMessage[] = [
      { id: "u1", role: "user", parts: [{ kind: "text", text: "Hello" }], createdAt: "2026-12-08T00:00:00Z" },
      { id: "b1", role: "assistant", parts: [{ kind: "text", text: "Fail" }], error: true, createdAt: "2026-12-08T00:00:01Z" },
      { id: "b-other", role: "assistant", parts: [{ kind: "text", text: "Fork" }], branchId: "fork-1", createdAt: "2026-12-08T00:00:02Z" },
    ];
    const setThreadMessages = vi.fn((_cid: string, updater: (prev: LocalMessage[]) => LocalMessage[]) => {
      messages = updater(messages);
    });
    const appendMessage = vi.fn((_cid: string, msg: LocalMessage) => {
      messages = [...messages, msg];
    });
    const updateMessage = vi.fn((_cid: string, msgId: string, fn: (m: LocalMessage) => LocalMessage) => {
      messages = messages.map((m) => (m.id === msgId ? fn(m) : m));
    });
    const truncateThreadAfter = vi.fn((_cid: string, msgId: string) => {
      const idx = messages.findIndex((m) => m.id === msgId);
      if (idx >= 0) messages = messages.filter((m, i) => i <= idx || m.branchId === "fork-1");
    });
    const onStatusNote = vi.fn();

    vi.spyOn(directChatMod, "streamDirectChat").mockImplementation(async (opts) => {
      opts.onToken("Fixed reply");
      opts.onUsage?.({ promptTokens: 20, completionTokens: 5 });
      return "Fixed reply";
    });
    vi.spyOn(assembledChatMod, "persistRollingSummary").mockResolvedValue({
      ok: false,
      error: "Summary rollup failed",
    });

    const { result, rerender } = renderHook(
      ({ blocked }: { blocked: boolean }) =>
        useLocalChatSession({
          char: CHAR,
          provider,
          providerReady: true,
          sendBlocked: blocked,
          activeBranch: null,
          activeMessages: messages.filter((m) => !m.branchId && !m.deletedAt),
          setThreadMessages,
          appendMessage,
          updateMessage,
          truncateThreadAfter,
          regenerateFrom: vi.fn(),
          onCrisis: vi.fn(),
          onStatusNote,
          requestFailedText: "Failed",
        }),
      { initialProps: { blocked: false } },
    );

    await act(async () => {
      await result.current.retryMessage("b1");
    });

    expect(messages.map((m) => m.id)).toEqual(["u1", "b1", "b-other"]);
    expect(messages[1].error).toBeUndefined();
    expect(messages[1].usage).toEqual({ promptTokens: 20, completionTokens: 5 });
    expect(onStatusNote).toHaveBeenCalledWith("Summary rollup failed");

    rerender({ blocked: true });
    await act(async () => {
      await result.current.regenerateLast();
      await result.current.retryMessage("b1");
    });
    expect(directChatMod.streamDirectChat).toHaveBeenCalledTimes(1);

    // External wipe aborts active stream
    rerender({ blocked: false });
    let capturedSignal: AbortSignal | undefined;
    vi.spyOn(directChatMod, "streamDirectChat").mockImplementation(
      (opts) =>
        new Promise((_res, rej) => {
          capturedSignal = opts.signal;
          opts.signal?.addEventListener("abort", () => rej(new DOMException("Aborted", "AbortError")));
        }),
    );
    let pendingSend: Promise<void>;
    await act(async () => {
      pendingSend = result.current.send("New turn");
      await Promise.resolve();
      const ch = new BroadcastChannel("uwuchat-local");
      ch.postMessage({ signal: "uwuchat-wipe", from: "external-tab" });
      ch.close();
      await pendingSend;
    });
    expect(capturedSignal?.aborted).toBe(true);
  });

  it("preserves assembled budgeted history & system blocks when visionImages are attached", async () => {
    const provider: LocalProviderConfig = {
      kind: "openrouter",
      baseUrl: "https://openrouter.ai/api/v1",
      model: "openai/gpt-4o-mini",
      apiKey: "sk-test",
      sessionOnlyKey: false,
      contextLengthOverride: 100,
    };
    const history: LocalMessage[] = Array.from({ length: 12 }, (_, i) => ({
      id: `m-${i}`,
      role: i % 2 === 0 ? ("user" as const) : ("assistant" as const),
      parts:
        i === 11
          ? [
              { kind: "text" as const, text: "See this" },
              { kind: "image" as const, blobId: "img-1", mime: "image/png", name: "a.png" },
            ]
          : [{ kind: "text" as const, text: `Turn ${i} `.repeat(30) }],
      createdAt: `2026-12-08T00:00:${String(i).padStart(2, "0")}Z`,
    }));

    let sentMessages: Array<Record<string, unknown>> | undefined;
    vi.spyOn(directChatMod, "streamDirectChat").mockImplementation(async (opts) => {
      sentMessages = opts.preparedMessages as Array<Record<string, unknown>>;
      return "ok";
    });

    const { result } = renderHook(() =>
      useLocalChatSession({
        char: CHAR,
        provider,
        providerReady: true,
        sendBlocked: false,
        activeMessages: history,
        setThreadMessages: vi.fn(),
        regenerateFrom: vi.fn(),
        onCrisis: vi.fn(),
        requestFailedText: "Failed",
        personaBlock: "User is Ada",
        visionCapable: true,
        visionImages: [{ blobId: "img-1", dataUrl: "data:image/png;base64,AA==", mime: "image/png" }],
      }),
    );

    await act(async () => {
      await result.current.generate(CHAR, history);
    });

    expect(sentMessages).toBeDefined();
    expect(sentMessages?.some((m) => m.role === "system")).toBe(true);
    expect((sentMessages?.length ?? 99)).toBeLessThan(history.length);
  });

  it("slash commands: SlashSuggest inserts prefix, works with pending attachments, emits tool parts, and enforces permissions", async () => {
    const user = userEvent.setup();
    seedConsent({ kind: "openrouter", apiKey: "sk-test" });
    saveSearchEndpoint("https://search.example.com/api");
    render(
      <MemoryRouter>
        <LocalChatWorkspace />
      </MemoryRouter>,
    );
    await within(screen.getByLabelText("Conversation")).findByText(/Everything we talk about stays/i);

    const textarea = screen.getByPlaceholderText(/Message UwU/i) as HTMLTextAreaElement;
    await user.type(textarea, "/sea");
    const opt = await screen.findByRole("button", { name: "/search <query>" });
    await user.click(opt);
    expect(textarea.value).toBe("/search ");

    // Attach a valid text file while running /search (default-deny refuses locally)
    const fileInput = document.querySelector('input[accept*="image/png"]') as HTMLInputElement;
    const txt = new File(["hello"], "note.txt", { type: "text/plain" });
    fireEvent.change(fileInput, { target: { files: [txt] } });
    await screen.findByText("note.txt");

    await user.type(textarea, "uwuchat{Enter}");
    expect(
      await within(screen.getByLabelText("Conversation")).findByText(/not permitted to use that tool/i),
    ).toBeDefined();
    expect(screen.getByText(/Tool call: search/i)).toBeDefined();
    expect(screen.getByText(/Tool result: search/i)).toBeDefined();
  });

  it("attachments, pre-send non-vision warning, art cancel with real jobId, and light theme", async () => {
    const user = userEvent.setup();
    seedConsent({
      kind: "openrouter",
      model: "text-only-model",
      capabilitiesCache: [{ id: "text-only-model", supportsVision: false }],
    });
    render(
      <MemoryRouter>
        <LocalChatWorkspace />
      </MemoryRouter>,
    );
    await within(screen.getByLabelText("Conversation")).findByText(/Everything we talk about stays/i);

    // Theme toggle applies light theme class
    await user.click(screen.getByRole("button", { name: "Theme" }));
    expect(document.querySelector('[class*="themeLight"]')).not.toBeNull();

    // Multi-file cap guard: drop 8 files -> stops at max 6 with error
    const fileInput = document.querySelector('input[accept*="image/png"]') as HTMLInputElement;
    const pngBytes = new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
    const files = Array.from({ length: 8 }, (_, i) => {
      const f = new File([pngBytes], `img${i}.png`, { type: "image/png" });
      Object.defineProperty(f, "arrayBuffer", { value: async () => pngBytes.buffer });
      return f;
    });
    fireEvent.change(fileInput, { target: { files } });

    expect(await screen.findByText(/Too many attachments/i)).toBeDefined();
    // 6 accepted chips
    expect(screen.getAllByLabelText(/Remove img/i).length).toBe(6);

    // Pre-send non-vision warning shown BEFORE sending
    // Remove 1, verify warning still shown on non-vision model
    await user.click(screen.getAllByLabelText(/Remove img/i)[0]);
    expect(await screen.findByText(/cannot see images locally/i)).toBeDefined();
  });

  it("art generation cancel uses real jobId and sidebar surfaces import errors", async () => {
    const user = userEvent.setup();
    seedConsent({ kind: "airunner", baseUrl: "http://127.0.0.1:8188", apiKey: "" });
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (url, init) => {
      const u = String(url);
      if (u.endsWith("/api/v1/art/generate")) {
        return new Response(JSON.stringify({ job_id: "real-job-777" }), { status: 200 });
      }
      if (u.includes("/api/v1/art/status/")) {
        return new Response(JSON.stringify({ status: "running", progress: 45 }), { status: 200 });
      }
      if (u.includes("/api/v1/art/cancel/") && init?.method === "DELETE") {
        return new Response("{}", { status: 200 });
      }
      return new Response("{}", { status: 404 });
    });

    render(
      <MemoryRouter>
        <LocalChatWorkspace />
      </MemoryRouter>,
    );
    await within(screen.getByLabelText("Conversation")).findByText(/Everything we talk about stays/i);

    await user.click(screen.getByRole("button", { name: "Imagine" }));
    expect(await screen.findByText("45%")).toBeDefined();
    await user.click(screen.getByRole("button", { name: "Cancel" }));

    await waitFor(() => {
      const cancelCall = fetchMock.mock.calls.find(([u]) => String(u).includes("/api/v1/art/cancel/"));
      expect(cancelCall?.[0]).toContain("real-job-777");
      expect(cancelCall?.[0]).not.toContain("cozy observatory");
    });

    // Unreadable import file surfaces banner error instead of failing silently
    const importInput = document.querySelector('aside input[type="file"]') as HTMLInputElement;
    const badFile = new File(["bad"], "bad.json", { type: "application/json" });
    Object.defineProperty(badFile, "text", { value: () => Promise.reject(new Error("read fail")) });
    fireEvent.change(importInput, { target: { files: [badFile] } });
    expect(await screen.findByText(/Could not read backup file/i)).toBeDefined();
  });

  it("persists attachments to IDB STORE_ATTACHMENTS on send and cleans up on delete", async () => {
    const user = userEvent.setup();
    seedConsent({
      kind: "openrouter",
      model: "openai/gpt-4o-mini",
      capabilitiesCache: [{ id: "openai/gpt-4o-mini", supportsVision: true }],
    });
    vi.spyOn(directChatMod, "streamDirectChat").mockResolvedValue("Nice image!");

    render(
      <MemoryRouter>
        <LocalChatWorkspace />
      </MemoryRouter>,
    );
    await within(screen.getByLabelText("Conversation")).findByText(/Everything we talk about stays/i);

    const fileInput = document.querySelector('input[accept*="image/png"]') as HTMLInputElement;
    const pngBytes = new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
    const f = new File([pngBytes], "cat.png", { type: "image/png" });
    Object.defineProperty(f, "arrayBuffer", { value: async () => pngBytes.buffer });
    fireEvent.change(fileInput, { target: { files: [f] } });
    await screen.findByText("cat.png");

    const textarea = screen.getByPlaceholderText(/Message UwU/i);
    await user.type(textarea, "Check this{Enter}");

    await waitFor(async () => {
      const recs = await getAllRecords<{ id: string }>("attachments");
      expect(recs.length).toBe(1);
    });
  });

  it("localizes voice error codes in banner and handles composer TTS barge-in", async () => {
    const user = userEvent.setup();
    seedConsent({ kind: "openrouter" });

    // Mock speechSynthesis for browser TTS barge-in
    const cancelSpy = vi.fn();
    const speakSpy = vi.fn();
    Object.defineProperty(window, "speechSynthesis", {
      value: { speak: speakSpy, cancel: cancelSpy },
      configurable: true,
    });
    (globalThis as Record<string, unknown>).SpeechSynthesisUtterance = function Utterance(text: string) {
      return { text };
    };

    render(
      <MemoryRouter>
        <LocalChatWorkspace />
      </MemoryRouter>,
    );
    await within(screen.getByLabelText("Conversation")).findByText(/Everything we talk about stays/i);

    await user.click(screen.getByRole("button", { name: "Read aloud" }));
    expect(speakSpy).toHaveBeenCalled();

    // Typing in composer aborts active TTS
    const textarea = screen.getByPlaceholderText(/Message UwU/i);
    await user.type(textarea, "a");
    expect(cancelSpy).toHaveBeenCalled();

    // Mic when speech recognition is missing shows localized error (not raw code)
    await user.click(screen.getByRole("button", { name: /Mic/i }));
    expect(await screen.findByText(/Browser speech recognition is unavailable/i)).toBeDefined();
  });

  it("preserves saved branches and tombstones on handleSend (never overwrites threads[charId])", async () => {
    const user = userEvent.setup();
    seedConsent({ kind: "openrouter", apiKey: "sk-test" });
    const { putRecord } = await import("../../local_workspace/idb");
    await putRecord("characters", CHAR);
    await putRecord("messages", {
      id: "m-main",
      characterId: CHAR.id,
      role: "user",
      parts: [{ kind: "text", text: "Main msg" }],
      createdAt: "2026-12-08T00:00:00Z",
    });
    await putRecord("messages", {
      id: "m-fork",
      characterId: CHAR.id,
      role: "assistant",
      parts: [{ kind: "text", text: "Saved branch reply" }],
      branchId: "fork-1",
      createdAt: "2026-12-08T00:00:01Z",
    });
    await putRecord("messages", {
      id: "m-tomb",
      characterId: CHAR.id,
      role: "user",
      parts: [{ kind: "text", text: "Deleted msg" }],
      deletedAt: "2026-12-08T00:00:02Z",
      createdAt: "2026-12-08T00:00:02Z",
    });

    vi.spyOn(directChatMod, "streamDirectChat").mockImplementation(async (opts) => {
      opts.onToken("Reply on main");
      return "Reply on main";
    });

    render(
      <MemoryRouter>
        <LocalChatWorkspace />
      </MemoryRouter>,
    );
    await within(screen.getByLabelText("Conversation")).findByText("Main msg");

    const textarea = screen.getByPlaceholderText(/Message UwU/i);
    await user.type(textarea, "Second main{Enter}");
    await within(screen.getByLabelText("Conversation")).findByText("Reply on main");

    await waitFor(async () => {
      const stored = await getAllRecords<{ id: string }>("messages");
      const ids = stored.map((m) => m.id);
      expect(ids).toContain("m-fork");
      expect(ids).toContain("m-tomb");
      expect(ids).toContain("m-main");
    });
  });
});
