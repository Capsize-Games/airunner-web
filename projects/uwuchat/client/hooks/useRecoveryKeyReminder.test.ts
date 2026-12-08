// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, renderHook } from "@testing-library/react";
import {
  RECOVERY_SKIP_KEY,
  useRecoveryKeyReminder,
} from "./useRecoveryKeyReminder";

afterEach(() => {
  cleanup();
  window.localStorage.removeItem(RECOVERY_SKIP_KEY);
  vi.restoreAllMocks();
});

describe("useRecoveryKeyReminder", () => {
  it("tracks and clears the setup skip reminder", () => {
    const { result, rerender } = renderHook(
      ({ enabled }) => useRecoveryKeyReminder(enabled),
      { initialProps: { enabled: false } },
    );
    expect(result.current.skipped).toBe(false);
    act(() => {
      result.current.markSkipped();
    });
    expect(result.current.skipped).toBe(true);
    expect(window.localStorage.getItem(RECOVERY_SKIP_KEY)).toBe("1");

    rerender({ enabled: true });
    expect(result.current.skipped).toBe(false);
    expect(window.localStorage.getItem(RECOVERY_SKIP_KEY)).toBeNull();
  });

  it("handles storage errors gracefully without throwing", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("quota");
    });
    const { result } = renderHook(() => useRecoveryKeyReminder(false));
    expect(result.current.skipped).toBe(false);
    act(() => {
      result.current.markSkipped();
    });
    expect(result.current.skipped).toBe(true);
  });
});
