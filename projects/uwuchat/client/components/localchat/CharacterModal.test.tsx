// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "../../i18n";
import * as avatarStore from "../../local_workspace/avatarStore";
import { DEFAULT_PROVIDER, EMPTY_TOOL_PERMISSIONS } from "../../local_workspace/defaults";
import type { LocalCharacter } from "../../local_workspace/types";
import * as voice from "../../local_workspace/voice";
import { clearAllBrowserUwUChatData } from "../../local_workspace/workspaceStore";
import CharacterModal from "./CharacterModal";

function makePngFile(): File {
  const bytes = new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0, 0, 0, 0]);
  return new File([bytes], "avatar.png", { type: "image/png" });
}

const baseChar: LocalCharacter = {
  id: "char-1",
  name: "Kestrel",
  tagline: "Lorekeeper",
  systemPrompt: "Prompt",
  greeting: "Hello",
  accent: "#38bdf8",
  temperature: 0.8,
  createdAt: "2026-12-01T00:00:00.000Z",
  avatarBlobId: "avatar-old",
  voiceId: "",
  toolPermissions: { ...EMPTY_TOOL_PERMISSIONS },
};

describe("CharacterModal", () => {
  beforeEach(async () => {
    await clearAllBrowserUwUChatData();
    await i18n.changeLanguage("en");
    if (!URL.createObjectURL) {
      URL.createObjectURL = vi.fn(() => "blob:preview");
    } else {
      vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:preview");
    }
    if (!URL.revokeObjectURL) {
      URL.revokeObjectURL = vi.fn();
    } else {
      vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
    }
  });

  afterEach(async () => {
    vi.restoreAllMocks();
    cleanup();
    await clearAllBrowserUwUChatData();
    await i18n.changeLanguage("en");
  });

  it("happy: saves unified ToolPermissions, AIRunner+browser voiceId, and cropped avatar", async () => {
    const user = userEvent.setup();
    vi.spyOn(voice, "fetchAirunnerVoices").mockResolvedValueOnce(["kokoro-1"]);
    Object.defineProperty(window, "speechSynthesis", {
      configurable: true,
      value: { getVoices: () => [{ name: "Samantha", voiceURI: "Samantha" }] },
    });
    const cropped = { blob: new Blob(["webp"], { type: "image/webp" }), mime: "image/webp" };
    vi.spyOn(avatarStore, "canProcessImages").mockReturnValue(true);
    vi.spyOn(avatarStore, "cropSquareResize").mockResolvedValueOnce(cropped);
    const saveSpy = vi.spyOn(avatarStore, "saveAvatarBlob").mockResolvedValueOnce("avatar-new");
    const delSpy = vi.spyOn(avatarStore, "deleteAvatarBlob").mockResolvedValueOnce();
    const revokeSpy = vi.spyOn(avatarStore, "revokeAvatarUrl").mockImplementation(() => {});

    const onSave = vi.fn();
    const onClose = vi.fn();
    render(
      <CharacterModal
        editing={baseChar}
        provider={{ ...DEFAULT_PROVIDER, kind: "airunner", baseUrl: "http://127.0.0.1:8080/v1" }}
        providerReady
        onClose={onClose}
        onSave={onSave}
      />,
    );

    const voiceSelect = screen.getByLabelText(/^Voice$/i);
    await waitFor(() => expect(screen.getByRole("option", { name: "kokoro-1" })).toBeDefined());
    expect(screen.getByRole("option", { name: "Samantha" })).toBeDefined();
    expect(screen.getByRole("option", { name: "Default voice" })).toBeDefined();
    await user.selectOptions(voiceSelect, "kokoro-1");

    await user.click(screen.getByLabelText(/Allow web search/i));
    await user.click(screen.getByLabelText(/Allow generating images/i));

    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    await user.upload(fileInput, makePngFile());

    await user.click(screen.getByRole("button", { name: /Save Character/i }));

    await waitFor(() => expect(onSave).toHaveBeenCalledTimes(1));
    expect(saveSpy).toHaveBeenCalledWith(cropped);
    expect(revokeSpy).toHaveBeenCalledWith("avatar-old");
    expect(delSpy).toHaveBeenCalledWith("avatar-old");
    const saved = onSave.mock.calls[0][0];
    expect(saved.voiceId).toBe("kokoro-1");
    expect(saved.avatarBlobId).toBe("avatar-new");
    expect(saved.toolPermissions).toEqual({
      allowNetwork: true,
      allowExec: false,
      allowMemory: false,
      allowImage: true,
    });
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("happy: removing existing avatar deletes IDB blob and revokes cached URL on save", async () => {
    const user = userEvent.setup();
    const delSpy = vi.spyOn(avatarStore, "deleteAvatarBlob").mockResolvedValueOnce();
    const revokeSpy = vi.spyOn(avatarStore, "revokeAvatarUrl").mockImplementation(() => {});
    const onSave = vi.fn();

    render(
      <CharacterModal
        editing={baseChar}
        provider={DEFAULT_PROVIDER}
        providerReady={false}
        onClose={() => {}}
        onSave={onSave}
      />,
    );

    await user.click(screen.getByRole("button", { name: /^Remove$/i }));
    await user.click(screen.getByRole("button", { name: /Save Character/i }));

    await waitFor(() => expect(onSave).toHaveBeenCalledTimes(1));
    expect(revokeSpy).toHaveBeenCalledWith("avatar-old");
    expect(delSpy).toHaveBeenCalledWith("avatar-old");
    expect(onSave.mock.calls[0][0].avatarBlobId).toBeUndefined();
  });

  it("sad: delete requires ConfirmModal and crop/save failure displays alert without closing", async () => {
    const user = userEvent.setup();
    const onDelete = vi.fn();
    const onSave = vi.fn();
    const onClose = vi.fn();
    vi.spyOn(avatarStore, "canProcessImages").mockReturnValue(true);
    vi.spyOn(avatarStore, "cropSquareResize").mockRejectedValueOnce(new Error("Canvas decode failed"));

    render(
      <CharacterModal
        editing={baseChar}
        provider={DEFAULT_PROVIDER}
        providerReady={false}
        onClose={onClose}
        onSave={onSave}
        onDelete={onDelete}
      />,
    );

    // Delete asks confirmation first
    await user.click(screen.getByRole("button", { name: /^Delete$/i }));
    expect(onDelete).not.toHaveBeenCalled();
    const confirmDialog = screen.getByRole("alertdialog");
    expect(confirmDialog).toBeDefined();
    await user.click(within(confirmDialog).getByRole("button", { name: /^Cancel$/i }));
    expect(screen.queryByRole("alertdialog")).toBeNull();

    // Confirm delete executes onDelete + onClose
    await user.click(screen.getByRole("button", { name: /^Delete$/i }));
    await user.click(
      within(screen.getByRole("alertdialog")).getByRole("button", { name: /^Delete$/i }),
    );
    expect(onDelete).toHaveBeenCalledWith("char-1");
    expect(onClose).toHaveBeenCalledTimes(1);

    // Crop failure shows alert cleanly
    cleanup();
    onClose.mockReset();
    render(
      <CharacterModal
        editing={null}
        provider={DEFAULT_PROVIDER}
        providerReady={false}
        onClose={onClose}
        onSave={onSave}
      />,
    );
    await user.type(screen.getByPlaceholderText(/Kestrel/i), "Lyra");
    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    await user.upload(fileInput, makePngFile());
    await user.click(screen.getByRole("button", { name: /Save Character/i }));
    expect(await screen.findByRole("alert")).toBeDefined();
    expect(onSave).not.toHaveBeenCalled();
    expect(onClose).not.toHaveBeenCalled();
  });

  it("bad: blocks SVG avatar upload and never calls saveAvatarBlob", async () => {
    const saveSpy = vi.spyOn(avatarStore, "saveAvatarBlob");
    render(
      <CharacterModal
        editing={null}
        provider={DEFAULT_PROVIDER}
        providerReady={false}
        onClose={() => {}}
        onSave={() => {}}
      />,
    );
    const svg = new File(["<svg></svg>"], "evil.svg", { type: "image/svg+xml" });
    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    fireEvent.change(fileInput, { target: { files: [svg] } });
    expect(await screen.findByText(/SVG and HTML uploads are blocked/i)).toBeDefined();
    expect(saveSpy).not.toHaveBeenCalled();
  });
});
