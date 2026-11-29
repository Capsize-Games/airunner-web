import { act, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { useLocalStorage } from "./useLocalStorage";

const KEY = "companion_window_test";

afterEach(() => localStorage.removeItem(KEY));

describe("useLocalStorage across windows", () => {
  it("updates a companion window when another window changes the selected item", () => {
    const { result } = renderHook(() => useLocalStorage<number | null>(KEY, null));

    act(() => {
      window.dispatchEvent(new StorageEvent("storage", {
        key: KEY,
        newValue: "42",
      }));
    });

    expect(result.current[0]).toBe(42);
  });

  it("ignores changes to other stored preferences", () => {
    const { result } = renderHook(() => useLocalStorage<number | null>(KEY, null));

    act(() => {
      window.dispatchEvent(new StorageEvent("storage", {
        key: "another_preference",
        newValue: "42",
      }));
    });

    expect(result.current[0]).toBeNull();
  });
});
