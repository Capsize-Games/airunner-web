// @vitest-environment jsdom
import "fake-indexeddb/auto";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import "../../i18n";
import i18n from "../../i18n";
import { persistPendingAttachments } from "../../local_workspace/attachments";
import { clearAllBrowserUwUChatData } from "../../local_workspace/workspaceStore";
import type { LocalCharacter, LocalMessage } from "../../local_workspace/types";
import LocalMessageBubble from "./LocalMessageBubble";
import LocalThreadView from "./LocalThreadView";

const CHAR: LocalCharacter = {
  id: "char-1",
  name: "Kestrel",
  tagline: "Lorekeeper",
  systemPrompt: "Be helpful",
  greeting: "Hello",
  accent: "#38bdf8",
  temperature: 0.7,
  createdAt: "2026-12-08T00:00:00.000Z",
};

describe("LocalMessageBubble & LocalThreadView (Stage 2)", () => {
  beforeEach(async () => {
    window.localStorage.clear();
    await clearAllBrowserUwUChatData();
    await i18n.changeLanguage("en");
    URL.createObjectURL = vi.fn(() => "blob:mock-url");
    URL.revokeObjectURL = vi.fn();
  });

  afterEach(async () => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("happy: code-block copy extracts only pre text (not message body) and highlights both user and assistant", async () => {
    const user = userEvent.setup();
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });

    const userMsg: LocalMessage = {
      id: "u1",
      role: "user",
      parts: [{ kind: "text", text: "Show me alpha code" }],
      createdAt: "2026-12-08T00:00:00.000Z",
    };
    const botMsg: LocalMessage = {
      id: "b1",
      role: "assistant",
      parts: [{ kind: "text", text: "Intro alpha prose\n\n```ts\nconst x = 42;\n```\n\nOutro text" }],
      createdAt: "2026-12-08T00:00:05.000Z",
    };

    render(
      <>
        <LocalMessageBubble
          message={userMsg}
          character={CHAR}
          highlightQuery="alpha"
          copied={false}
          onCopy={vi.fn()}
          onSaveEdit={vi.fn()}
          onDelete={vi.fn()}
          onRetry={vi.fn()}
          onRegenerate={vi.fn()}
        />
        <LocalMessageBubble
          message={botMsg}
          character={CHAR}
          highlightQuery="alpha"
          copied={false}
          onCopy={vi.fn()}
          onSaveEdit={vi.fn()}
          onDelete={vi.fn()}
          onRetry={vi.fn()}
          onRegenerate={vi.fn()}
        />
      </>,
    );

    const marks = document.querySelectorAll("mark");
    expect(marks.length).toBe(2);
    expect(marks[0].textContent).toBe("alpha");
    expect(marks[1].textContent).toBe("alpha");

    await user.click(screen.getByRole("button", { name: /Copy code/i }));
    expect(writeText).toHaveBeenCalledTimes(1);
    expect(writeText).toHaveBeenCalledWith("const x = 42;\n");
    expect(writeText.mock.calls[0][0]).not.toContain("Intro alpha prose");
  });

  it("happy/bad: renders image from IDB, file chip, and tool_call/tool_result with safe links only", async () => {
    const pngBytes = new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
    await persistPendingAttachments([
      { blobId: "img-idb-1", blob: new Blob([pngBytes], { type: "image/png" }), mime: "image/png", name: "pic.png" },
    ]);

    const msg: LocalMessage = {
      id: "b2",
      role: "assistant",
      parts: [
        { kind: "text", text: "Result ready" },
        { kind: "image", blobId: "img-idb-1", mime: "image/png", name: "pic.png" },
        { kind: "file", blobId: "file-1", name: "notes.md", mime: "text/markdown" },
        { kind: "tool_call", callId: "c1", name: "search", args: "uwuchat" },
        {
          kind: "tool_result",
          callId: "c1",
          name: "search",
          output: "1. Docs",
          sources: ["https://example.com/docs", "javascript:alert(1)"],
        },
      ],
      createdAt: "2026-12-08T00:01:00.000Z",
    };

    const { unmount } = render(
      <LocalMessageBubble
        message={msg}
        character={CHAR}
        highlightQuery=""
        copied={false}
        onCopy={vi.fn()}
        onSaveEdit={vi.fn()}
        onDelete={vi.fn()}
        onRetry={vi.fn()}
        onRegenerate={vi.fn()}
      />,
    );

    const img = await screen.findByAltText("pic.png");
    expect((img as HTMLImageElement).src).toBe("blob:mock-url");
    expect(screen.getByText("notes.md")).toBeDefined();
    expect(screen.getByText("text/markdown")).toBeDefined();
    expect(screen.getByText(/Tool call: search/i)).toBeDefined();
    expect(screen.getByText(/Tool result: search/i)).toBeDefined();

    const safeLink = screen.getByRole("link", { name: "https://example.com/docs" });
    expect(safeLink.getAttribute("rel")).toContain("noopener");
    expect(screen.queryByText("javascript:alert(1)")).toBeNull();

    unmount();
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:mock-url");
  });

  it("sad: TTS button stops active speech instead of restarting, and displays browser voice badge", async () => {
    const user = userEvent.setup();
    const onSpeak = vi.fn();
    const onStopSpeech = vi.fn();
    const msg: LocalMessage = {
      id: "b3",
      role: "assistant",
      parts: [{ kind: "text", text: "Read this aloud" }],
      createdAt: "2026-12-08T00:02:00.000Z",
    };

    const { rerender } = render(
      <LocalMessageBubble
        message={msg}
        character={CHAR}
        highlightQuery=""
        copied={false}
        onCopy={vi.fn()}
        onSaveEdit={vi.fn()}
        onDelete={vi.fn()}
        onRetry={vi.fn()}
        onRegenerate={vi.fn()}
        onSpeak={onSpeak}
        onStopSpeech={onStopSpeech}
        speaking={false}
        voiceBackend="browser"
      />,
    );

    expect(screen.getByText("Browser voice")).toBeDefined();
    await user.click(screen.getByRole("button", { name: "Read aloud" }));
    expect(onSpeak).toHaveBeenCalledWith("Read this aloud");

    rerender(
      <LocalMessageBubble
        message={msg}
        character={CHAR}
        highlightQuery=""
        copied={false}
        onCopy={vi.fn()}
        onSaveEdit={vi.fn()}
        onDelete={vi.fn()}
        onRetry={vi.fn()}
        onRegenerate={vi.fn()}
        onSpeak={onSpeak}
        onStopSpeech={onStopSpeech}
        speaking={true}
        voiceBackend="browser"
      />,
    );

    await user.click(screen.getByRole("button", { name: "Stop" }));
    expect(onStopSpeech).toHaveBeenCalledTimes(1);
    expect(onSpeak).toHaveBeenCalledTimes(1);
  });

  it("happy: LocalThreadView shows Jump to latest when scrolled away and snaps back on click", async () => {
    const user = userEvent.setup();
    const msgs: LocalMessage[] = [
      { id: "m1", role: "user", parts: [{ kind: "text", text: "Hi" }], createdAt: "2026-12-08T00:00:00Z" },
    ];
    render(
      <LocalThreadView
        messages={msgs}
        character={CHAR}
        highlightQuery=""
        copiedId=""
        onCopy={vi.fn()}
        onSaveEdit={vi.fn()}
        onDelete={vi.fn()}
        onRetry={vi.fn()}
        onRegenerate={vi.fn()}
      />,
    );

    const container = screen.getByLabelText("Conversation");
    Object.defineProperty(container, "scrollHeight", { value: 1200, configurable: true });
    Object.defineProperty(container, "clientHeight", { value: 400, configurable: true });
    Object.defineProperty(container, "scrollTop", { value: 100, writable: true, configurable: true });

    fireEvent.scroll(container);
    const jumpBtn = await screen.findByRole("button", { name: /Jump to latest/i });
    await user.click(jumpBtn);
    await waitFor(() => {
      expect(container.scrollTop).toBe(1200);
    });
    expect(screen.queryByRole("button", { name: /Jump to latest/i })).toBeNull();
  });
});
