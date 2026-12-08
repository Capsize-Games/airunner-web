// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { RecoveryKeyStep } from "./RecoveryKeyStep";

const hookState = vi.hoisted(() => ({
  status: null as { enabled: boolean } | null,
  loading: false,
  keyOnce: null as string | null,
  busy: false,
  error: "",
  notice: "",
}));

vi.mock("../../hooks/useRecoveryKeySettings", () => ({
  useRecoveryKeySettings: () => ({
    status: hookState.status,
    loading: hookState.loading,
    keyOnce: hookState.keyOnce,
    busy: hookState.busy,
    error: hookState.error,
    notice: hookState.notice,
    runAction: vi.fn(),
    clearKey: () => {
      hookState.keyOnce = null;
    },
  }),
}));

vi.mock("react-i18next", () => ({
  useTranslation: () => ({ t: (key: string) => key }),
}));

function resetHook() {
  hookState.status = null;
  hookState.loading = false;
  hookState.keyOnce = null;
  hookState.busy = false;
  hookState.error = "";
  hookState.notice = "";
  window.localStorage.removeItem("uwuchat_setup_recovery_skipped");
}

afterEach(() => {
  cleanup();
  resetHook();
});

describe("RecoveryKeyStep", () => {
  it("explains the loss condition and gates skip on acknowledgement", () => {
    hookState.status = { enabled: false };
    const onSkip = vi.fn();
    render(<RecoveryKeyStep onDone={() => {}} onSkip={onSkip} />);
    expect(screen.getByText("setup.steps.recovery_desc")).toBeTruthy();
    expect(
      screen.getByText("setup.steps.recovery_loss_note"),
    ).toBeTruthy();
    const skip = screen.getByText("setup.steps.recovery_skip");
    expect(
      (skip as HTMLButtonElement).disabled,
    ).toBe(true);
    fireEvent.click(screen.getByText("setup.steps.recovery_skip_ack"));
    fireEvent.click(skip);
    expect(onSkip).toHaveBeenCalledTimes(1);
    expect(
      window.localStorage.getItem("uwuchat_setup_recovery_skipped"),
    ).toBe("1");
  });

  it("offers continue when a key already exists", () => {
    hookState.status = { enabled: true };
    const onDone = vi.fn();
    render(<RecoveryKeyStep onDone={onDone} onSkip={() => {}} />);
    fireEvent.click(screen.getByText("setup.steps.done"));
    expect(onDone).toHaveBeenCalledTimes(1);
  });

  it("shows the once-only key and completes on save", () => {
    hookState.keyOnce = "WORD-ONE WORD-TWO";
    const onDone = vi.fn();
    render(<RecoveryKeyStep onDone={onDone} onSkip={() => {}} />);
    expect(screen.getByText("WORD-ONE WORD-TWO")).toBeTruthy();
    fireEvent.click(screen.getByText("auth.recovery_key.saved_done"));
    expect(onDone).toHaveBeenCalledTimes(1);
  });

  it("surfaces a wrong-password failure without advancing", () => {
    hookState.status = { enabled: false };
    hookState.error = "wrong-password";
    const onDone = vi.fn();
    render(<RecoveryKeyStep onDone={onDone} onSkip={() => {}} />);
    expect(
      screen.getByText(
        "settings.account.recovery_key.errors.wrong-password",
      ),
    ).toBeTruthy();
    expect(onDone).not.toHaveBeenCalled();
  });
});
