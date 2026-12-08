// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import EncryptionLockedGate from "./EncryptionLockedGate";

const ws = vi.hoisted(() => ({
  locked: false,
  resumeAfterUnlock: vi.fn(),
}));
const auth = vi.hoisted(() => ({
  isAuthenticated: true,
  accessToken: "locked-token",
  acceptTokens: vi.fn(),
}));
const capsize = vi.hoisted(() => ({
  unlockCapsizeLogin: vi.fn(),
}));
const localNodeState = vi.hoisted(() => ({
  value: false,
}));

vi.mock("@/features/api/WsApiClient", () => ({
  isUnlockRequired: () => ws.locked,
  resumeAfterUnlock: (...args: unknown[]) =>
    ws.resumeAfterUnlock(...args),
  resumeAfterEncryptionUnlock: (...args: unknown[]) =>
    ws.resumeAfterUnlock(...args),
}));

vi.mock("../../hooks/useAuth", () => ({
  useAuth: () => auth,
}));

vi.mock("../../hooks/useLocalNode", () => ({
  useLocalNode: () => localNodeState.value,
}));

vi.mock("../../api/capsize", () => ({
  unlockCapsizeLogin: (...args: unknown[]) =>
    capsize.unlockCapsizeLogin(...args),
}));

vi.mock("react-i18next", () => ({
  useTranslation: () => ({ t: (key: string) => key }),
}));

function resetAll() {
  ws.locked = false;
  ws.resumeAfterUnlock.mockReset();
  auth.isAuthenticated = true;
  auth.acceptTokens.mockReset().mockResolvedValue(undefined);
  capsize.unlockCapsizeLogin.mockReset();
  localNodeState.value = false;
  vi.unstubAllGlobals();
}

afterEach(() => {
  cleanup();
  resetAll();
});

describe("EncryptionLockedGate", () => {
  it("stays hidden without a lock episode", () => {
    const { container } = render(<EncryptionLockedGate />);
    expect(container.textContent).toBe("");
  });

  it("shows the password prompt for a lock at mount", async () => {
    ws.locked = true;
    render(<EncryptionLockedGate />);
    expect(
      await screen.findByText("auth.locked.title"),
    ).toBeTruthy();
    expect(
      screen.getByText("auth.locked.password_label"),
    ).toBeTruthy();
    expect(
      screen.getByText("auth.locked.safe_note"),
    ).toBeTruthy();
  });

  it("appears when the lock event fires after mount", async () => {
    render(<EncryptionLockedGate />);
    expect(screen.queryByText("auth.locked.title")).toBeNull();
    window.dispatchEvent(
      new Event("airunner:encryption-unlock-required"),
    );
    expect(
      await screen.findByText("auth.locked.title"),
    ).toBeTruthy();
  });

  it("unlocks via /api/v1/auth/unlock first and calls resumeAfterUnlock", async () => {
    ws.locked = true;
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({
        unlocked: true,
        access_token: "generic-access",
        refresh_token: "generic-refresh",
      }),
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<EncryptionLockedGate />);
    const input = (await screen.findByLabelText(
      "auth.locked.password_label",
    )) as HTMLInputElement;
    fireEvent.change(input, { target: { value: "s3cret" } });
    fireEvent.click(screen.getByText("auth.locked.unlock"));
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/auth/unlock",
        expect.objectContaining({ method: "POST" }),
      );
    });
    expect(capsize.unlockCapsizeLogin).not.toHaveBeenCalled();
    expect(auth.acceptTokens).toHaveBeenCalledWith(
      "generic-access",
      "generic-refresh",
    );
    expect(ws.resumeAfterUnlock).toHaveBeenCalledTimes(1);
    await waitFor(() => {
      expect(screen.queryByText("auth.locked.title")).toBeNull();
    });
  });

  it("falls back to /api/v1/auth/capsize/unlock when generic endpoint returns 404", async () => {
    ws.locked = true;
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({ ok: false, status: 404 }),
    );
    capsize.unlockCapsizeLogin.mockResolvedValue({
      access_token: "new-access",
      refresh_token: "new-refresh",
    });
    render(<EncryptionLockedGate />);
    const input = (await screen.findByLabelText(
      "auth.locked.password_label",
    )) as HTMLInputElement;
    fireEvent.change(input, { target: { value: "s3cret" } });
    fireEvent.click(screen.getByText("auth.locked.unlock"));
    await waitFor(() => {
      expect(capsize.unlockCapsizeLogin).toHaveBeenCalledWith(
        "locked-token",
        "s3cret",
      );
    });
    expect(auth.acceptTokens).toHaveBeenCalledWith(
      "new-access",
      "new-refresh",
    );
    expect(ws.resumeAfterUnlock).toHaveBeenCalledTimes(1);
  });

  it("stays locked with an error on wrong password without falling back", async () => {
    ws.locked = true;
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({ ok: false, status: 400 }),
    );
    render(<EncryptionLockedGate />);
    const input = (await screen.findByLabelText(
      "auth.locked.password_label",
    )) as HTMLInputElement;
    fireEvent.change(input, { target: { value: "wrong" } });
    fireEvent.click(screen.getByText("auth.locked.unlock"));
    expect(
      await screen.findByText("auth.locked.unlock_failed"),
    ).toBeTruthy();
    expect(capsize.unlockCapsizeLogin).not.toHaveBeenCalled();
    expect(auth.acceptTokens).not.toHaveBeenCalled();
    expect(ws.resumeAfterUnlock).not.toHaveBeenCalled();
  });
});
