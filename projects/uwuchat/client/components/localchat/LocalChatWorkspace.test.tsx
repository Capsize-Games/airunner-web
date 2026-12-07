// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { detectCrisisTheme } from "../../local_workspace/crisisDetector";
import LocalChatWorkspace from "./LocalChatWorkspace";

describe("LocalChatWorkspace (zero-account localStorage mode)", () => {
  beforeEach(() => {
    window.localStorage.clear();
    window.sessionStorage.clear();
    Element.prototype.scrollIntoView = vi.fn();
  });

  afterEach(() => {
    cleanup();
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

  it("lets users open Provider Setup for OpenRouter, AI Runner Local, and Ollama", async () => {
    const user = userEvent.setup();
    window.localStorage.setItem(
      "uwuchat_local_v1_consent",
      JSON.stringify({
        accepted: true,
        acceptedAt: "2026-12-07T00:00:00Z",
        ageConfirmed18Plus: true,
        aiDisclosureConfirmed: true,
      }),
    );
    render(
      <MemoryRouter>
        <LocalChatWorkspace />
      </MemoryRouter>,
    );
    await user.click(screen.getByRole("button", { name: "Connect Model" }));
    expect(screen.getByText(/Connect Your AI Model/i)).toBeDefined();
    await user.click(screen.getByRole("button", { name: /AI Runner Local/i }));
    expect(
      screen.getByText(/airunner-headless --host 127\.0\.0\.1 --port 8080/i),
    ).toBeDefined();
    await user.click(screen.getByRole("button", { name: /Save & Use/i }));
    expect(
      window.localStorage.getItem("uwuchat_local_v1_provider"),
    ).toContain('"kind":"airunner"');
  });

  it("detects crisis themes strictly client-side", () => {
    expect(detectCrisisTheme("Hello, how are you today?")).toBe(false);
    expect(detectCrisisTheme("I want to die tonight")).toBe(true);
    expect(detectCrisisTheme("thinking about self-harm")).toBe(true);
  });
});
