// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import ForgotPasswordPage from "./ForgotPasswordPage";

vi.mock("react-i18next", async (importOriginal) => {
  const actual =
    await importOriginal<typeof import("react-i18next")>();
  return {
    ...actual,
    useTranslation: () => ({ t: (key: string) => key }),
  };
});

const fetchMock = vi.fn();

function renderPage() {
  return render(
    <MemoryRouter>
      <ForgotPasswordPage />
    </MemoryRouter>,
  );
}

function capabilities(smtpEnabled: boolean) {
  return Promise.resolve({
    ok: true,
    json: () =>
      Promise.resolve({ smtp_enabled: smtpEnabled }),
  });
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  fetchMock.mockReset();
});

describe("ForgotPasswordPage SMTP capability", () => {
  it("hides the dead email form when SMTP is off", async () => {
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockImplementation((url: string) =>
      String(url).includes("/capabilities")
        ? capabilities(false)
        : Promise.reject(new Error("must not POST when SMTP is off")),
    );
    renderPage();
    expect(
      await screen.findByText("auth.password_reset.smtp_off_title"),
    ).toBeTruthy();
    expect(
      screen.getByText("auth.password_reset.smtp_off_operator"),
    ).toBeTruthy();
    expect(
      screen.queryByText("auth.password_reset.email_label"),
    ).toBeNull();
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("shows the email form when SMTP is on", async () => {
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockImplementation((url: string) =>
      String(url).includes("/capabilities")
        ? capabilities(true)
        : Promise.resolve({ ok: true, json: () => Promise.resolve({}) }),
    );
    renderPage();
    const email = (await screen.findAllByRole("textbox"))[0];
    fireEvent.change(email, { target: { value: "sam@example.com" } });
    fireEvent.click(screen.getByText("auth.password_reset.send_link"));
    await waitFor(() => {
      expect(
        screen.getByText("auth.password_reset.sent_message"),
      ).toBeTruthy();
    });
    const posts = fetchMock.mock.calls.filter(([url]) =>
      String(url).includes("/password-reset/request"),
    );
    expect(posts).toHaveLength(1);
  });

  it("fails open to the form when capabilities are unreachable", async () => {
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockRejectedValue(new Error("offline"));
    renderPage();
    await waitFor(() => {
      expect(
        screen.getByText("auth.password_reset.request_title"),
      ).toBeTruthy();
    });
  });
});
