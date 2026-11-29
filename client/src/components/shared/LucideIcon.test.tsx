/**
 * LucideIcon name-map coverage.
 *
 * Guards issue #309: TopBar's Disputes row renders
 * <LucideIcon name="triangle-alert" />, which returned null before the
 * triangle-alert MAP entry existed.
 */
import { describe, it, expect, vi } from "vitest";
import { render } from "@testing-library/react";
import LucideIcon from "./LucideIcon";

describe("LucideIcon", () => {
  it("renders triangle-alert instead of null", () => {
    const { container } = render(
      <LucideIcon name="triangle-alert" />,
    );
    expect(container.querySelector("svg")).not.toBeNull();
  });

  it("returns null and warns for unknown names", () => {
    const warn = vi.spyOn(console, "warn");
    warn.mockImplementation(() => {});
    const { container } = render(
      <LucideIcon name="no-such-icon" />,
    );
    expect(container.innerHTML).toBe("");
    expect(warn).toHaveBeenCalledWith(
      'LucideIcon: unknown icon "no-such-icon"',
    );
    warn.mockRestore();
  });
});
