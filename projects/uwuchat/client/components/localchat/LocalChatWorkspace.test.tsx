// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "../../i18n";
import { detectCrisisTheme } from "../../local_workspace/crisisDetector";
import { validateDirectBaseUrl } from "../../local_workspace/directChatClient";
import { estimateBrowserUwUChatBytes, loadStoredProvider, normalizeImportedWorkspace } from "../../local_workspace/storage";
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
    await user.type(openrouterInput, "sk-or-private-secret");

    await user.click(screen.getByRole("button", { name: /AI Runner Local/i }));
    const airunnerInput = screen.getByPlaceholderText(
      /loopback_token/i,
    ) as HTMLInputElement;
    expect(airunnerInput.value).toBe("");

    await user.click(screen.getByRole("button", { name: /Save & Use/i }));
    const stored = window.localStorage.getItem("uwuchat_local_v1_provider");
    expect(stored).toContain('"kind":"airunner"');
    expect(stored).not.toContain("sk-or-private-secret");
  });

  it("keeps localStorage strictly empty after Wipe", async () => {
    const user = userEvent.setup();
    seedConsent();
    render(
      <MemoryRouter>
        <LocalChatWorkspace />
      </MemoryRouter>,
    );
    expect(estimateBrowserUwUChatBytes().bytes).toBeGreaterThan(0);
    await user.click(screen.getByRole("button", { name: /^Wipe$/i }));
    expect(screen.getByRole("alertdialog")).toBeDefined();
    const wipeBtns = screen.getAllByRole("button", { name: /^Wipe$/i });
    await user.click(wipeBtns[wipeBtns.length - 1]);
    expect(estimateBrowserUwUChatBytes().bytes).toBe(0);
    expect(window.localStorage.getItem("uwuchat_local_v1_characters")).toBeNull();
    expect(window.localStorage.getItem("uwuchat_local_v1_threads")).toBeNull();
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
    expect(() => normalizeImportedWorkspace("{bad-json")).toThrow();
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
