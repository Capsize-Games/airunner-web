// @vitest-environment jsdom
import "fake-indexeddb/auto";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "../../i18n";
import { detectCrisisTheme } from "../../local_workspace/crisisDetector";
import { validateDirectBaseUrl } from "../../local_workspace/directChatClient";
import { getAllRecords } from "../../local_workspace/idb";
import {
  loadStoredProvider,
  normalizeImportedWorkspace,
} from "../../local_workspace/storage";
import {
  clearAllBrowserUwUChatData,
  estimateBrowserUwUChatBytes,
} from "../../local_workspace/workspaceStore";
import LocalChatWorkspace from "./LocalChatWorkspace";

function seedConsent(): void {
  window.localStorage.setItem(
    "uwuchat_local_v1_consent",
    JSON.stringify({
      accepted: true,
      acceptedAt: "2026-12-07T00:00:00Z",
      ageConfirmed18Plus: true,
      aiDisclosureConfirmed: true,
    }),
  );
}

describe("LocalChatWorkspace (zero-account localStorage mode)", () => {
  beforeEach(async () => {
    window.localStorage.clear();
    window.sessionStorage.clear();
    await clearAllBrowserUwUChatData();
    Element.prototype.scrollIntoView = vi.fn();
    await i18n.changeLanguage("en");
  });

  afterEach(async () => {
    cleanup();
    await i18n.changeLanguage("en");
  });

  it("shows 18+ & AI disclosure gate first, then unlocks localStorage chat", async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <LocalChatWorkspace />
      </MemoryRouter>,
    );
    expect(screen.getByText(/Before you start/i)).toBeDefined();
    const checkboxes = screen.getAllByRole("checkbox");
    for (const box of checkboxes) {
      await user.click(box);
    }
    await user.click(
      screen.getByRole("button", { name: /Enter Private Chat/i }),
    );
    expect(screen.queryByText(/Before you start/i)).toBeNull();
    expect(
      window.localStorage.getItem("uwuchat_local_v1_consent"),
    ).toContain('"accepted":true');
    expect(screen.getAllByText("UwU").length).toBeGreaterThan(0);
  });

  it("isolates API keys across provider tabs in Provider Setup", async () => {
    const user = userEvent.setup();
    seedConsent();
    render(
      <MemoryRouter>
        <LocalChatWorkspace />
      </MemoryRouter>,
    );
    await user.click(screen.getByRole("button", { name: "Connect Model" }));
    expect(screen.getByText(/Connect Your AI Model/i)).toBeDefined();
    const openrouterInput = screen.getByPlaceholderText("sk-or-v1-...");
    await user.type(openrouterInput, "[REDACTED]");

    await user.click(screen.getByRole("button", { name: /AI Runner Local/i }));
    const airunnerInput = screen.getByPlaceholderText(
      /loopback_token/i,
    ) as HTMLInputElement;
    expect(airunnerInput.value).toBe("");

    await user.click(screen.getByRole("button", { name: /Save & Use/i }));
    const stored = window.localStorage.getItem("uwuchat_local_v1_provider");
    expect(stored).toContain('"kind":"airunner"');
    expect(stored).not.toContain("[REDACTED]");
  });

  it("keeps zero footprint after Wipe across IDB + storage", async () => {
    const user = userEvent.setup();
    seedConsent();
    render(
      <MemoryRouter>
        <LocalChatWorkspace />
      </MemoryRouter>,
    );
    await waitFor(async () => {
      expect((await estimateBrowserUwUChatBytes()).bytes).toBeGreaterThan(0);
    });
    await user.click(screen.getByRole("button", { name: /^Wipe$/i }));
    expect(screen.getByRole("alertdialog")).toBeDefined();
    const wipeBtns = screen.getAllByRole("button", { name: /^Wipe$/i });
    await user.click(wipeBtns[wipeBtns.length - 1]);
    await waitFor(async () => {
      expect(await estimateBrowserUwUChatBytes()).toEqual({
        bytes: 0,
        characterCount: 0,
        messageCount: 0,
      });
    });
    expect(window.localStorage.getItem("uwuchat_local_v1_characters")).toBeNull();
    expect(window.localStorage.getItem("uwuchat_local_v1_threads")).toBeNull();
    expect(await getAllRecords("messages")).toEqual([]);
    expect(await getAllRecords("characters")).toEqual([]);
  });

  it("edits a message in place and marks it edited", async () => {
    const user = userEvent.setup();
    seedConsent();
    render(
      <MemoryRouter>
        <LocalChatWorkspace />
      </MemoryRouter>,
    );
    await within(screen.getByLabelText('Conversation')).findByText(
      /Everything we talk about stays/i,
    );
    await user.click(screen.getByTitle("Edit"));
    const editor = screen.getByLabelText("Edit");
    await user.clear(editor);
    await user.type(editor, "Edited greeting here");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(
      await within(screen.getByLabelText("Conversation")).findByText(
        "Edited greeting here",
      ),
    ).toBeDefined();
    expect(screen.getByText("(edited)")).toBeDefined();
  });

  it("restores the starter greeting when the greeting is deleted", async () => {
    const user = userEvent.setup();
    seedConsent();
    render(
      <MemoryRouter>
        <LocalChatWorkspace />
      </MemoryRouter>,
    );
    await within(screen.getByLabelText('Conversation')).findByText(
      /Everything we talk about stays/i,
    );
    await user.click(screen.getByTitle("Delete"));
    expect(screen.getByRole("alertdialog")).toBeDefined();
    const delBtns = screen.getAllByRole("button", { name: /^Delete$/i });
    await user.click(delBtns[delBtns.length - 1]);
    expect(
      await within(screen.getByLabelText("Conversation")).findByText(
        /Everything we talk about stays/i,
      ),
    ).toBeDefined();
  });

  it("searches the thread and reports no matches safely", async () => {
    const user = userEvent.setup();
    seedConsent();
    render(
      <MemoryRouter>
        <LocalChatWorkspace />
      </MemoryRouter>,
    );
    await within(screen.getByLabelText('Conversation')).findByText(
      /Everything we talk about stays/i,
    );
    await user.click(screen.getByRole("button", { name: "Search" }));
    const box = screen.getByPlaceholderText(/Search messages/i);
    await user.type(box, "browser");
    expect(await screen.findByText("1 of 1")).toBeDefined();
    await user.clear(box);
    await user.type(box, "zyzxq-no-such-word");
    expect(await screen.findByText("No matches.")).toBeDefined();
  });

  it("switches UI language live inside /chat", async () => {
    const user = userEvent.setup();
    seedConsent();
    render(
      <MemoryRouter>
        <LocalChatWorkspace />
      </MemoryRouter>,
    );
    const select = screen.getByRole("combobox", { name: /Language/i });
    await user.selectOptions(select, "ja");
    expect(screen.getByRole("button", { name: /新規キャラクター/i })).toBeDefined();
  });

  it("migrates retired OpenRouter model IDs to the current default", () => {
    window.localStorage.setItem(
      "uwuchat_local_v1_provider",
      JSON.stringify({
        kind: "openrouter",
        baseUrl: "https://openrouter.ai/api/v1",
        model: "google/gemini-2.5-flash",
        apiKey: "",
        sessionOnlyKey: false,
      }),
    );
    expect(loadStoredProvider().model).toBe("openai/gpt-4o-mini");
  });

  it("rejects malformed JSON, neutralizes backup injection, and pins provider URLs", () => {
    expect(() => normalizeImportedWorkspace("{bad-json}")).toThrow();
    expect(() => normalizeImportedWorkspace('{"characters":[]}')).toThrow();
    const crafted = JSON.stringify({
      characters: [
        {
          id: "__proto__",
          name: "TestBot",
          accent: "#fff; background-image: url(https://evil.tld)",
          greeting: "Hi",
        },
      ],
      provider: { kind: "openrouter", baseUrl: "https://evil.tld" },
    });
    const norm = normalizeImportedWorkspace(crafted);
    expect(norm.characters[0].id).not.toBe("__proto__");
    expect(norm.characters[0].accent).toMatch(/^#[0-9a-fA-F]{6}$/);
    expect("provider" in norm).toBe(false);
    expect(validateDirectBaseUrl("openrouter", "https://evil.tld")).toBe(
      "https://openrouter.ai/api/v1",
    );
    expect(() => validateDirectBaseUrl("airunner", "https://evil.tld")).toThrow();
    expect(validateDirectBaseUrl("airunner", "http://127.0.0.1:8080")).toBe(
      "http://127.0.0.1:8080/v1",
    );
    expect(detectCrisisTheme("Hello, how are you today?")).toBe(false);
    expect(detectCrisisTheme("I want to die tonight")).toBe(true);
    expect(detectCrisisTheme("thinking about self-harm")).toBe(true);
  });
});
