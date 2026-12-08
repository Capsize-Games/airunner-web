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
  reconnectWs: vi.fn(),
}));
const auth = vi.hoisted(() => ({
  isAuthenticated: true,
  accessToken: "locked-token",
  acceptTokens: vi.fn(),
}));
const capsize = vi.hoisted(() => ({
  unlockCapsizeLogin: vi.fn(),
}));

vi.mock("@/features/api/WsApiClient", () => ({
  isUnlockRequired: () => ws.locked,
  reconnectWs: (...args: unknown[]) => ws.reconnectWs(...args),
}));

vi.mock("../../hooks/useAuth", () => ({
  useAuth: () => auth,
}));

vi.mock("../../hooks/useLocalNode", () => ({
  useLocalNode: () => false,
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
  ws.reconnectWs.mockReset();
  auth.isAuthenticated = true;
  auth.acceptTokens.mockReset().mockResolvedValue(undefined);
  capsize.unlockCapsizeLogin.mockReset();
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

  it("unlocks and reconnects on the correct secret", async () => {
    ws.locked = true;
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
    expect(ws.reconnectWs).toHaveBeenCalledTimes(1);
    await waitFor(() => {
      expect(screen.queryByText("auth.locked.title")).toBeNull();
    });
  });

  it("stays locked with an error on a wrong secret", async () => {
    ws.locked = true;
    capsize.unlockCapsizeLogin.mockRejectedValue(new Error("no"));
    render(<EncryptionLockedGate />);
    const input = (await screen.findByLabelText(
      "auth.locked.password_label",
    )) as HTMLInputElement;
    fireEvent.change(input, { target: { value: "wrong" } });
    fireEvent.click(screen.getByText("auth.locked.unlock"));
    expect(
      await screen.findByText("auth.locked.unlock_failed"),
    ).toBeTruthy();
    expect(
      screen.getByText("auth.locked.title"),
    ).toBeTruthy();
    expect(auth.acceptTokens).not.toHaveBeenCalled();
    expect(ws.reconnectWs).not.toHaveBeenCalled();
  });
});
