// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "../../i18n";
import * as memory from "../../local_workspace/memory";
import { clearAllBrowserUwUChatData } from "../../local_workspace/workspaceStore";
import MemoryPanel from "./MemoryPanel";

describe("MemoryPanel", () => {
  beforeEach(async () => {
    await clearAllBrowserUwUChatData();
    Element.prototype.scrollIntoView = vi.fn();
    await i18n.changeLanguage("en");
  });

  afterEach(async () => {
    vi.restoreAllMocks();
    cleanup();
    await clearAllBrowserUwUChatData();
    await i18n.changeLanguage("en");
  });

  it("happy: adds, pins, and deletes a fact, and closes on backdrop click", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    render(<MemoryPanel characterId="char-a" characterName="Kestrel" onClose={onClose} />);
    expect(screen.getByText(/No facts yet/i)).toBeDefined();
    await user.type(screen.getByPlaceholderText(/rainy-day/i), "Loves mint tea");
    await user.click(screen.getByRole("button", { name: /^Remember$/i }));
    expect(screen.getByText("Loves mint tea")).toBeDefined();
    await user.click(screen.getByRole("button", { name: /Pin/i }));
    expect(screen.getByRole("button", { name: /Unpin/i })).toBeDefined();

    await user.click(screen.getByText("Loves mint tea"));
    expect(onClose).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: /Delete/i }));
    expect(memory.listFacts("char-a")).toEqual([]);

    await user.click(screen.getByRole("dialog"));
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("sad: facts stay partitioned per character and pin/delete errors show alert", async () => {
    const user = userEvent.setup();
    memory.addFact("char-a", "Only for A");
    render(<MemoryPanel characterId="char-b" characterName="Lyra" onClose={() => {}} />);
    expect(screen.queryByText("Only for A")).toBeNull();
    expect(screen.getByText(/No facts yet/i)).toBeDefined();

    memory.addFact("char-b", "B fact");
    cleanup();
    render(<MemoryPanel characterId="char-b" characterName="Lyra" onClose={() => {}} />);
    vi.spyOn(memory, "setFactPinned").mockImplementationOnce(() => {
      throw new Error("Pin failed");
    });
    await user.click(screen.getByRole("button", { name: /^Pin$/i }));
    expect(screen.getByRole("alert").textContent).toBe("Pin failed");

    vi.spyOn(memory, "deleteFact").mockImplementationOnce(() => {
      throw new Error("Delete failed");
    });
    await user.click(screen.getByRole("button", { name: /^Delete$/i }));
    expect(screen.getByRole("alert").textContent).toBe("Delete failed");
  });

  it("bad: hostile fact text renders inert with no script execution", async () => {
    const user = userEvent.setup();
    memory.addFact("char-a", '<img src=x onerror="alert(1)"> bad');
    const { container } = render(
      <MemoryPanel characterId="char-a" characterName="Kestrel" onClose={() => {}} />,
    );
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("img")).toBeNull();
    await user.click(screen.getByRole("button", { name: /Delete/i }));
    expect(memory.listFacts("char-a")).toEqual([]);
  });
});
