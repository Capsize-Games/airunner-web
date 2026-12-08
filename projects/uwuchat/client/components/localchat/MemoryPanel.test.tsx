// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "../../i18n";
import { addFact, listFacts } from "../../local_workspace/memory";
import MemoryPanel from "./MemoryPanel";

describe("MemoryPanel", () => {
  beforeEach(async () => {
    window.localStorage.clear();
    Element.prototype.scrollIntoView = vi.fn();
    await i18n.changeLanguage("en");
  });

  afterEach(async () => {
    cleanup();
    await i18n.changeLanguage("en");
  });

  it("happy: adds, pins, and deletes a fact", async () => {
    const user = userEvent.setup();
    render(<MemoryPanel characterId="char-a" characterName="Kestrel" onClose={() => {}} />);
    expect(screen.getByText(/No facts yet/i)).toBeDefined();
    await user.type(screen.getByPlaceholderText(/rainy-day/i), "Loves mint tea");
    await user.click(screen.getByRole("button", { name: /^Remember$/i }));
    expect(screen.getByText("Loves mint tea")).toBeDefined();
    await user.click(screen.getByRole("button", { name: /Pin/i }));
    expect(screen.getByRole("button", { name: /Unpin/i })).toBeDefined();
    await user.click(screen.getByRole("button", { name: /Delete/i }));
    expect(listFacts("char-a")).toEqual([]);
  });

  it("sad: facts stay partitioned per character", () => {
    addFact("char-a", "Only for A");
    render(<MemoryPanel characterId="char-b" characterName="Lyra" onClose={() => {}} />);
    expect(screen.queryByText("Only for A")).toBeNull();
    expect(screen.getByText(/No facts yet/i)).toBeDefined();
  });

  it("bad: hostile fact text renders inert with no script execution", async () => {
    const user = userEvent.setup();
    addFact("char-a", '<img src=x onerror="alert(1)"> bad');
    const { container } = render(
      <MemoryPanel characterId="char-a" characterName="Kestrel" onClose={() => {}} />,
    );
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("img")).toBeNull();
    await user.click(screen.getByRole("button", { name: /Delete/i }));
    expect(listFacts("char-a")).toEqual([]);
  });
});
