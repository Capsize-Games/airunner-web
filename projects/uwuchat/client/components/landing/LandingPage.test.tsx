// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { I18nextProvider } from "react-i18next";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import i18n from "../../i18n";
import LandingPage from "./LandingPage";

async function renderLanding(): Promise<void> {
  await i18n.changeLanguage("en");
  render(
    <I18nextProvider i18n={i18n}>
      <MemoryRouter>
        <LandingPage />
      </MemoryRouter>
    </I18nextProvider>,
  );
}

describe("LandingPage (modern zero-account redesign)", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  afterEach(async () => {
    cleanup();
    await i18n.changeLanguage("en");
  });

  it("offers instant browser chat and local Capsize-Games/airunner install", async () => {
    await renderLanding();
    expect(screen.getByRole("heading", { level: 1 })).toBeDefined();
    const chatLinks = screen.getAllByRole("link", {
      name: /Launch Web App|Open Web Chat|Open Browser Chat|Open Chat/i,
    });
    expect(chatLinks.some((el) => el.getAttribute("href") === "/chat")).toBe(
      true,
    );
    expect(document.body.textContent).toContain("Capsize-Games/airunner");
    expect(document.body.textContent).toContain("IndexedDB");
    expect(document.body.textContent).not.toContain("Honest Limits");
  });

  it("has no paid subscriptions, pricing funnel, or register wall", async () => {
    await renderLanding();
    expect(screen.queryByText(/messages \/ month/i)).toBeNull();
    expect(screen.queryByText(/subscribe/i)).toBeNull();
    const hrefs = Array.from(document.querySelectorAll("a")).map(
      (a) => a.getAttribute("href") ?? "",
    );
    expect(hrefs.some((h) => h.includes("/register"))).toBe(false);
  });

  it("switches install tabs to show AI Runner commands and Linux + Windows desktop downloads", async () => {
    const user = userEvent.setup();
    await renderLanding();
    await user.click(
      screen.getByRole("tab", { name: /Local AI Engine/i }),
    );
    expect(document.body.textContent).toContain(
      "airunner-headless --host 127.0.0.1 --port 8080",
    );
    // Two "Desktop App" tabs exist (hero preview first, install second).
    const desktopTabs = screen.getAllByRole("tab", {
      name: /^Desktop App$/,
    });
    expect(desktopTabs.length).toBe(2);
    await user.click(desktopTabs[1]);
    const debLink = screen.getByRole("link", { name: /Linux \(\.deb\)/i });
    const winLink = screen.getByRole("link", { name: /Windows x64 \(\.zip\)/i });
    const tarLink = screen.getByRole("link", { name: /Linux Portable \(\.tar\.gz\)/i });
    const shaLink = screen.getByRole("link", { name: /SHA-256 Checksums/i });
    expect(debLink.getAttribute("href")).toBe("/downloads/UwUChat-3.0.0-linux-x86_64.deb");
    expect(winLink.getAttribute("href")).toBe("/downloads/UwUChat-3.0.0-windows-x64.zip");
    expect(tarLink.getAttribute("href")).toBe("/downloads/UwUChat-3.0.0-linux-x86_64.tar.gz");
    expect(shaLink.getAttribute("href")).toBe("/downloads/SHA256SUMS.txt");
  });

  it("shows both hero CTAs, Desktop/Web comparison cards, Desktop default install tab, and preview toggle", async () => {
    const user = userEvent.setup();
    await renderLanding();

    const downloadCta = screen.getByRole("link", {
      name: /Download Desktop App/i,
    });
    expect(downloadCta.getAttribute("href")).toBe("#install");
    const launchCta = screen.getByRole("link", { name: /Launch Web App/i });
    expect(launchCta.getAttribute("href")).toBe("/chat");

    expect(
      screen.getByRole("heading", { level: 3, name: /^UwUChat Desktop$/ }),
    ).toBeDefined();
    expect(
      screen.getByRole("heading", { level: 3, name: /^UwUChat Web$/ }),
    ).toBeDefined();

    // Install section defaults to the Desktop tab with no click needed.
    const desktopTabs = screen.getAllByRole("tab", {
      name: /^Desktop App$/,
    });
    expect(desktopTabs[1].getAttribute("aria-selected")).toBe("true");
    expect(
      screen.getByRole("link", { name: /Windows x64 \(\.zip\)/i }),
    ).toBeDefined();
    expect(document.body.textContent).toContain("UwUChat-3.0.0-linux-x86_64.deb");

    // Hero preview defaults to Desktop; Web tab shows the browser chat mock.
    expect(desktopTabs[0].getAttribute("aria-selected")).toBe("true");
    expect(document.body.textContent).toContain("Mastodon");
    // Preview "Web App" tab precedes the install "Web App" tab in the DOM.
    await user.click(
      screen.getAllByRole("tab", { name: /^Web App$/ })[0],
    );
    expect(document.body.textContent).toContain(
      "Want to build a new character",
    );
  });

  it("states Apache-2.0 and the owner ETH donation address", async () => {
    await renderLanding();
    expect(document.body.textContent).toContain("Apache-2.0");
    expect(document.body.textContent).toContain(
      "0x4897273460cbE91Fc0a843c53AAf7737b5f5Fa29",
    );
  });

  it("switches UI language when user selects Japanese, Spanish, or Arabic RTL", async () => {
    const user = userEvent.setup();
    await renderLanding();
    const langSelect = screen.getAllByRole("combobox", { name: /Language/i })[0];

    await user.selectOptions(langSelect, "ja");
    expect(screen.getByRole("heading", { level: 1 }).textContent).toContain(
      "プライベートAIコンパニオン",
    );
    expect(document.body.textContent).toContain("チャットを開く");
    expect(window.localStorage.getItem("airunner_ui_lang")).toBe("ja");
    expect(document.documentElement.dir).toBe("ltr");

    await user.selectOptions(langSelect, "es");
    expect(screen.getByRole("heading", { level: 1 }).textContent).toContain(
      "Compañeros de IA privados",
    );
    expect(document.body.textContent).toContain("Términos de Servicio");
    expect(document.documentElement.dir).toBe("ltr");

    await user.selectOptions(langSelect, "ar");
    expect(document.documentElement.lang).toBe("ar");
    expect(document.documentElement.dir).toBe("rtl");

    await user.selectOptions(langSelect, "en");
    expect(document.documentElement.lang).toBe("en");
    expect(document.documentElement.dir).toBe("ltr");
  });
});
