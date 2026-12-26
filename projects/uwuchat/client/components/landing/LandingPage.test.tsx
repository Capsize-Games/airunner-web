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

describe("LandingPage (Android + Desktop + Web, clean layout)", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  afterEach(async () => {
    cleanup();
    await i18n.changeLanguage("en");
  });

  it("features Android, Desktop, and Web apps with direct download and chat links", async () => {
    await renderLanding();
    expect(screen.getByRole("heading", { level: 1 }).textContent).toContain(
      "Private chat, open feeds, local AI.",
    );

    expect(
      screen.getByRole("heading", { level: 3, name: /^UwUChat for Android$/ }),
    ).toBeDefined();
    expect(
      screen.getByRole("heading", { level: 3, name: /^UwUChat Desktop$/ }),
    ).toBeDefined();
    expect(
      screen.getByRole("heading", { level: 3, name: /^UwUChat Web$/ }),
    ).toBeDefined();

    const apkLink = screen.getByRole("link", { name: /^Android APK$/i });
    const debLink = screen.getByRole("link", { name: /Linux \(\.deb\)/i });
    const winLink = screen.getByRole("link", { name: /Windows \(\.zip\)/i });
    const tarLink = screen.getByRole("link", { name: /\.tar\.gz/i });
    const shaLink = screen.getByRole("link", { name: /SHA-256 Checksums/i });
    expect(apkLink.getAttribute("href")).toBe(
      "/downloads/UwUChat-4.1.7-android-arm64.apk",
    );
    expect(debLink.getAttribute("href")).toBe(
      "/downloads/UwUChat-4.1.0-linux-x86_64.deb",
    );
    expect(winLink.getAttribute("href")).toBe(
      "/downloads/UwUChat-3.0.0-windows-x64.zip",
    );
    expect(tarLink.getAttribute("href")).toBe(
      "/downloads/UwUChat-4.1.0-linux-x86_64.tar.gz",
    );
    expect(shaLink.getAttribute("href")).toBe("/downloads/SHA256SUMS.txt");

    const chatLinks = screen.getAllByRole("link", {
      name: /Launch Web Chat|Open Web Chat|Web Chat/i,
    });
    expect(chatLinks.some((el) => el.getAttribute("href") === "/chat")).toBe(
      true,
    );
  });

  it("switches preview tabs between Android, Desktop, and Web and beacons stats", async () => {
    const user = userEvent.setup();
    const counted: string[] = [];
    window.capsizeCount = (p: string) => counted.push(p);
    await renderLanding();

    const androidTab = screen.getByRole("tab", { name: /^Android$/ });
    const desktopTab = screen.getByRole("tab", { name: /^Desktop$/ });
    const webTab = screen.getByRole("tab", { name: /^Web$/ });

    expect(androidTab.getAttribute("aria-selected")).toBe("true");
    expect(document.body.textContent).toContain("Qwen3 4B");

    await user.click(desktopTab);
    expect(desktopTab.getAttribute("aria-selected")).toBe("true");
    expect(document.body.textContent).toContain("local SQLite");

    await user.click(webTab);
    expect(webTab.getAttribute("aria-selected")).toBe("true");
    expect(document.body.textContent).toContain("IndexedDB");

    await user.click(screen.getByRole("link", { name: /^Android APK$/i }));
    expect(counted).toContain("/event/showcase/platform-desktop");
    expect(counted).toContain("/event/download/android-apk");
    delete window.capsizeCount;
  });

  it("uses extensionless /download and /security links and has no paywalls or register walls", async () => {
    await renderLanding();
    expect(screen.queryByText(/messages \/ month/i)).toBeNull();
    expect(screen.queryByText(/subscribe/i)).toBeNull();

    const hrefs = Array.from(document.querySelectorAll("a")).map(
      (a) => a.getAttribute("href") ?? "",
    );
    expect(hrefs).toContain("/download");
    expect(hrefs).toContain("/pro");
    expect(hrefs).toContain("/security");
    expect(hrefs.some((h) => h.endsWith(".html"))).toBe(false);
    expect(hrefs.some((h) => h.includes("/register"))).toBe(false);
    expect(document.body.textContent).toContain(
      "0x4897273460cbE91Fc0a843c53AAf7737b5f5Fa29",
    );
  });

  it("switches UI language when user selects Japanese, Spanish, or Arabic RTL", async () => {
    const user = userEvent.setup();
    await renderLanding();
    const langSelect = screen.getAllByRole("combobox", { name: /Language/i })[0];

    await user.selectOptions(langSelect, "ja");
    expect(window.localStorage.getItem("airunner_ui_lang")).toBe("ja");
    expect(document.documentElement.dir).toBe("ltr");

    await user.selectOptions(langSelect, "es");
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
