// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import AuthSlashCommandMenu, {
  buildSlashOptions,
  executeAuthSlashCommand,
} from "./AuthSlashCommandMenu";

const authState = vi.hoisted(() => ({
  is_superuser: false,
}));

vi.mock("../../../hooks/useAuth", () => ({
  useAuth: () => ({ user: authState }),
}));

afterEach(() => {
  cleanup();
  authState.is_superuser = false;
});

describe("AuthSlashCommandMenu (CodeModePicker retirement)", () => {
  it("lists only read-only discovery commands for non-superusers", () => {
    const opts = buildSlashOptions("/", false);
    expect(opts.map((o) => o.command)).toEqual([
      "/help",
      "/skills",
      "/mcp",
      "/tools",
    ]);
  });

  it("includes /mode commands only when superuser is true", () => {
    const opts = buildSlashOptions("/mode", true);
    expect(opts.some((o) => o.command === "/mode off")).toBe(true);
    expect(opts.some((o) => o.command === "/mode architect")).toBe(true);
    expect(opts.some((o) => o.command === "/mode code")).toBe(true);
  });

  it("executes read-only discovery commands without mutating mode", () => {
    const onSelectCodeMode = vi.fn();
    for (const cmd of ["/help", "/skills", "/mcp", "/tools"]) {
      const res = executeAuthSlashCommand(cmd, {
        isSuperuser: false,
        onSelectCodeMode,
      });
      expect(res.handled).toBe(true);
      expect(res.ok).toBe(true);
    }
    expect(onSelectCodeMode).not.toHaveBeenCalled();
  });

  it("rejects /mode for non-superusers and delegates for superusers", () => {
    const onSelectCodeMode = vi.fn();
    const denied = executeAuthSlashCommand("/mode code", {
      isSuperuser: false,
      onSelectCodeMode,
    });
    expect(denied.handled).toBe(true);
    expect(denied.ok).toBe(false);
    expect(onSelectCodeMode).not.toHaveBeenCalled();

    const allowed = executeAuthSlashCommand("/mode architect", {
      isSuperuser: true,
      onSelectCodeMode,
    });
    expect(allowed.handled).toBe(true);
    expect(allowed.ok).toBe(true);
    expect(onSelectCodeMode).toHaveBeenCalledWith("architect");

    const turnedOff = executeAuthSlashCommand("/mode off", {
      isSuperuser: true,
      onSelectCodeMode,
    });
    expect(turnedOff.ok).toBe(true);
    expect(onSelectCodeMode).toHaveBeenCalledWith(null);
  });

  it("rejects unknown slash commands locally without forwarding", () => {
    const onSelectCodeMode = vi.fn();
    const unknown = executeAuthSlashCommand("/exec rm -rf /", {
      isSuperuser: true,
      onSelectCodeMode,
    });
    expect(unknown.handled).toBe(true);
    expect(unknown.ok).toBe(false);
    expect(onSelectCodeMode).not.toHaveBeenCalled();
  });

  it("renders a compact / button without a sticky mode dropdown", () => {
    const onExecute = vi.fn();
    render(
      <AuthSlashCommandMenu
        input=""
        open={false}
        onToggle={() => {}}
        onClose={() => {}}
        onExecute={onExecute}
        notice={null}
        onDismissNotice={() => {}}
        codeModeActive={false}
        codeModeSlug="code"
      />,
    );
    expect(screen.getByLabelText("Slash commands")).toBeTruthy();
    expect(screen.queryByRole("listbox")).toBeNull();
    expect(screen.queryByText("Off")).toBeNull();
  });

  it("opens slash listbox when typing / and executes selected option", () => {
    const onExecute = vi.fn();
    const onClose = vi.fn();
    render(
      <AuthSlashCommandMenu
        input="/"
        open={false}
        onToggle={() => {}}
        onClose={onClose}
        onExecute={onExecute}
        notice={null}
        onDismissNotice={() => {}}
        codeModeActive={false}
        codeModeSlug="code"
      />,
    );
    expect(screen.getByRole("listbox")).toBeTruthy();
    fireEvent.click(screen.getByText("/tools"));
    expect(onExecute).toHaveBeenCalledWith("/tools");
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});
