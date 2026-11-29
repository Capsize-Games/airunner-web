/**
 * Tests for ChatHistoryPanel's conversation-list loading states.
 *
 * Covers:
 * - Cold cache (store cleared, as logout/login does): skeleton rows render
 *   while the first server fetch is in flight, not a blank/empty list.
 * - Warm cache: cached conversations render immediately without waiting on
 *   the server round-trip, and no skeleton is shown.
 * - Cold cache + empty server response: the empty message replaces the
 *   skeleton once the fetch completes.
 *
 * The IndexedDB stores are the real ones (fake-indexeddb via test-setup);
 * only the API client is mocked, so the cold-cache window is exercised
 * end-to-end through loadConversationsDB returning null.
 */

import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { ChatHistoryPanel } from "./ChatHistoryPanel";
import {
  saveConversationsDB,
  clearConversationsDB,
} from "../../hooks/conversationsDB";
import type { Conversation, ConversationListResponse } from "../../types/api";

const apiMocks = vi.hoisted(() => ({
  listConversations: vi.fn(),
  deleteConversation: vi.fn(),
}));

vi.mock("../../api/client", () => apiMocks);

function pendingFetch(): Promise<ConversationListResponse> {
  return new Promise<ConversationListResponse>(() => {});
}

function makeConversation(id: number, title: string): Conversation {
  return {
    id,
    title,
    current: false,
    created_at: "2026-08-01T10:00:00.000Z",
    updated_at: "2026-08-01T10:00:00.000Z",
  };
}

describe("ChatHistoryPanel loading states", () => {
  beforeEach(async () => {
    // Simulate the logout wipe that leaves a cold store for the next login.
    await clearConversationsDB();
    apiMocks.listConversations.mockReset();
    apiMocks.deleteConversation.mockReset();
  });

  afterEach(async () => {
    await clearConversationsDB();
  });

  it("renders skeleton rows on a cold cache while the server fetch is pending", () => {
    apiMocks.listConversations.mockReturnValue(pendingFetch());

    const { container } = render(
      <ChatHistoryPanel onSelectConversation={() => {}} />,
    );

    // Explicit loading state, not the "no conversations" empty message.
    expect(screen.getByRole("status")).toHaveAttribute(
      "aria-label",
      "Loading conversations",
    );
    expect(screen.queryByText(/No conversations yet/i)).not.toBeInTheDocument();
    expect(container.querySelectorAll(".skeletonRow")).toHaveLength(6);
  });

  it("replaces the skeleton with the conversation list once a cold fetch returns data", async () => {
    apiMocks.listConversations.mockResolvedValue({
      conversations: [makeConversation(1, "Hello from the server")],
    });

    render(<ChatHistoryPanel onSelectConversation={() => {}} />);

    expect(await screen.findByText("Hello from the server")).toBeInTheDocument();
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    expect(screen.queryByText(/No conversations yet/i)).not.toBeInTheDocument();
  });

  it("renders the cached list immediately on a warm cache without waiting on the server", async () => {
    await saveConversationsDB([makeConversation(7, "Cached chat")]);
    // The server never responds; the cached list must still appear.
    apiMocks.listConversations.mockReturnValue(pendingFetch());

    render(<ChatHistoryPanel onSelectConversation={() => {}} />);

    expect(await screen.findByText("Cached chat")).toBeInTheDocument();
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("shows the empty message once a cold fetch completes with no conversations", async () => {
    apiMocks.listConversations.mockResolvedValue({ conversations: [] });

    render(<ChatHistoryPanel onSelectConversation={() => {}} />);

    expect(
      await screen.findByText(/No conversations yet/i),
    ).toBeInTheDocument();
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });
});
