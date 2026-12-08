// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "../../i18n";
import * as directClient from "../../local_workspace/directChatClient";
import { DEFAULT_PROVIDER } from "../../local_workspace/defaults";
import type { LocalProviderConfig } from "../../local_workspace/types";
import {
  clearAllBrowserUwUChatData,
  loadSearchEndpoint,
  saveSearchEndpoint,
} from "../../local_workspace/workspaceStore";
import ProviderSetupModal from "./ProviderSetupModal";

describe("ProviderSetupModal", () => {
  beforeEach(async () => {
    await clearAllBrowserUwUChatData();
    await i18n.changeLanguage("en");
  });

  afterEach(async () => {
    vi.restoreAllMocks();
    cleanup();
    await clearAllBrowserUwUChatData();
    await i18n.changeLanguage("en");
  });

  it("happy: preserves all LocalProviderConfig fields across tab switches, probe, and save", async () => {
    const user = userEvent.setup();
    saveSearchEndpoint("https://search.local.test/api");
    const onSave = vi.fn();
    const onClose = vi.fn();
    const initial: LocalProviderConfig = {
      ...DEFAULT_PROVIDER,
      apiKey: "sk-test",
      autoSummarize: true,
      summarizerModel: "openai/gpt-4o-mini",
      contextLengthOverride: 16384,
      embeddingsMode: "local",
      voiceEndpoint: "http://127.0.0.1:8080",
      capabilitiesCache: [{ id: "cached-model", contextLength: 8192 }],
      capabilitiesUpdatedAt: "2026-12-01T00:00:00.000Z",
    };

    vi.spyOn(directClient, "probeDirectProvider").mockResolvedValueOnce({
      ok: true,
      models: ["probed-model"],
      message: "Connected",
      capabilities: [{ id: "probed-model", contextLength: 32768, supportsTools: true }],
    });

    render(<ProviderSetupModal config={initial} onSave={onSave} onClose={onClose} />);

    // Search endpoint loaded via workspaceStore; no example.com placeholder
    const searchInput = screen.getByLabelText(/Optional search endpoint/i) as HTMLInputElement;
    expect(searchInput.value).toBe("https://search.local.test/api");
    expect(searchInput.placeholder).not.toContain("example.com");

    // Switch embeddingsMode to cloud -> disclosure note appears
    const embSelect = screen.getByLabelText(/Semantic memory embeddings/i);
    await user.selectOptions(embSelect, "cloud");
    expect(
      screen.getByText(/Sends memory snippets to your configured OpenRouter embedding model/i),
    ).toBeDefined();

    // Switch tab to Ollama and back to OpenRouter
    await user.click(screen.getByRole("button", { name: /^Ollama$/i }));
    await user.click(screen.getByRole("button", { name: /^OpenRouter$/i }));

    // Test connection updates capabilitiesCache + capabilitiesUpdatedAt
    await user.click(screen.getByRole("button", { name: /Test Connection/i }));
    expect(await screen.findByText("Connected")).toBeDefined();

    // Update voiceEndpoint and Save
    const voiceInput = screen.getByLabelText(/Voice endpoint/i);
    await user.clear(voiceInput);
    await user.type(voiceInput, "http://127.0.0.1:9090");

    await user.click(screen.getByRole("button", { name: /Save & Use/i }));

    expect(onSave).toHaveBeenCalledTimes(1);
    const saved = onSave.mock.calls[0][0] as LocalProviderConfig;
    expect(saved.autoSummarize).toBe(true);
    expect(saved.summarizerModel).toBe("openai/gpt-4o-mini");
    expect(saved.contextLengthOverride).toBe(16384);
    expect(saved.embeddingsMode).toBe("cloud");
    expect(saved.voiceEndpoint).toBe("http://127.0.0.1:9090");
    expect(saved.searchEndpoint).toBe("https://search.local.test/api");
    expect(saved.capabilitiesCache?.[0].id).toBe("probed-model");
    expect(saved.capabilitiesUpdatedAt).toBeTruthy();
    expect(loadSearchEndpoint()).toBe("https://search.local.test/api");
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("sad: rejects non-HTTPS off-loopback search or voice endpoints without saving", async () => {
    const user = userEvent.setup();
    const onSave = vi.fn();
    const onClose = vi.fn();

    render(
      <ProviderSetupModal config={{ ...DEFAULT_PROVIDER }} onSave={onSave} onClose={onClose} />,
    );

    await user.type(
      screen.getByLabelText(/Optional search endpoint/i),
      "http://public-search.invalid/api",
    );
    await user.click(screen.getByRole("button", { name: /Save & Use/i }));
    expect(screen.getByRole("alert")).toBeDefined();
    expect(onSave).not.toHaveBeenCalled();

    await user.clear(screen.getByLabelText(/Optional search endpoint/i));
    await user.type(screen.getByLabelText(/Voice endpoint/i), "http://public-voice.invalid/v1");
    await user.click(screen.getByRole("button", { name: /Save & Use/i }));
    expect(screen.getByRole("alert")).toBeDefined();
    expect(onSave).not.toHaveBeenCalled();
    expect(onClose).not.toHaveBeenCalled();
  });

  it("bad: blocks SSRF / credentialed search endpoint without persisting", async () => {
    const user = userEvent.setup();
    const onSave = vi.fn();

    render(
      <ProviderSetupModal config={{ ...DEFAULT_PROVIDER }} onSave={onSave} onClose={() => {}} />,
    );

    await user.type(
      screen.getByLabelText(/Optional search endpoint/i),
      "https://user:pass@169.254.169.254/latest",
    );
    await user.click(screen.getByRole("button", { name: /Save & Use/i }));
    expect(screen.getByRole("alert")).toBeDefined();
    expect(onSave).not.toHaveBeenCalled();
    expect(loadSearchEndpoint()).toBe("");
  });
});
