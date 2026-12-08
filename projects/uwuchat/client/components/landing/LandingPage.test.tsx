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
      name: /Launch in Browser|Open Chat|Open Browser Chat/i,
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

  it("switches install tabs to show AI Runner commands and Linux AppImage", async () => {
    const user = userEvent.setup();
    await renderLanding();
    await user.click(
      screen.getByRole("tab", { name: /Local AI Engine/i }),
    );
    expect(document.body.textContent).toContain(
      "airunner-headless --host 127.0.0.1 --port 8080",
    );
    await user.click(
      screen.getByRole("tab", { name: /Install Local Node App/i }),
    );
    const dl = screen.getByRole("link", { name: /Download Linux AppImage/i });
    expect(dl.getAttribute("href")).toContain(
      "UwUChat-LocalNode-0.1.0-x86_64.AppImage",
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
