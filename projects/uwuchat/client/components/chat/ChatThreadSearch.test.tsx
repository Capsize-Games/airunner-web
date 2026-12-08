// @vitest-environment jsdom
import { createRef } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import type { Message } from "../../types/api";
import ChatThreadSearch, { findThreadMatches } from "./ChatThreadSearch";

vi.mock("react-i18next", () => ({
  useTranslation: () => ({
    t: (_key: string, fallback?: string) => fallback ?? _key,
  }),
}));

afterEach(() => {
  cleanup();
});

const SAMPLE_MESSAGES: Message[] = [
  { role: "user", content: "First hello world" },
  { role: "assistant", content: "No match in this line" },
  { role: "user", content: "Second HELLO again" },
  { role: "assistant", content: "Third hello finale" },
];

describe("ChatThreadSearch (read-only)", () => {
  it("finds case-insensitive matches across loaded messages", () => {
    expect(findThreadMatches(SAMPLE_MESSAGES, "hello")).toEqual([0, 2, 3]);
    expect(findThreadMatches(SAMPLE_MESSAGES, "   ")).toEqual([]);
    expect(findThreadMatches(SAMPLE_MESSAGES, "missing")).toEqual([]);
  });

  it("toggles search, cycles next/prev matches, and renders highlights without edit/delete controls", () => {
    const containerRef = createRef<HTMLDivElement>();
    const container = document.createElement("div");
    Object.defineProperty(container, "scrollHeight", { value: 400 });
    containerRef.current = container;

    render(
      <ChatThreadSearch
        messages={SAMPLE_MESSAGES}
        containerRef={containerRef}
      />,
    );

    expect(screen.queryByRole("search")).toBeNull();
    fireEvent.click(screen.getByLabelText("Search thread"));
    expect(screen.getByRole("search")).toBeTruthy();

    const input = screen.getByLabelText("Search messages…");
    fireEvent.change(input, { target: { value: "hello" } });

    expect(screen.getByRole("status").textContent).toBe("1 / 3");
    expect(container.querySelector("button[aria-label*='Delete']")).toBeNull();
    expect(screen.queryByText(/delete/i)).toBeNull();
    expect(screen.queryByText(/edit/i)).toBeNull();

    fireEvent.click(screen.getByLabelText("Next match"));
    expect(screen.getByRole("status").textContent).toBe("2 / 3");

    fireEvent.click(screen.getByLabelText("Previous match"));
    expect(screen.getByRole("status").textContent).toBe("1 / 3");

    fireEvent.click(screen.getByLabelText("Previous match"));
    expect(screen.getByRole("status").textContent).toBe("3 / 3");
  });

  it("reports zero matches safely and closes cleanly", () => {
    const containerRef = createRef<HTMLDivElement>();
    render(
      <ChatThreadSearch
        messages={SAMPLE_MESSAGES}
        containerRef={containerRef}
      />,
    );
    fireEvent.click(screen.getByLabelText("Search thread"));
    const input = screen.getByLabelText("Search messages…");
    fireEvent.change(input, { target: { value: "zzzz-missing" } });
    expect(screen.getByRole("status").textContent).toBe("No matches");
    expect((screen.getByLabelText("Next match") as HTMLButtonElement).disabled).toBe(true);

    fireEvent.click(screen.getByLabelText("Close search"));
    expect(screen.queryByRole("search")).toBeNull();
  });
});
