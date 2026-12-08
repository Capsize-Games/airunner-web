// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { ChatHistoryPanel } from "./ChatHistoryPanel";

const bus = vi.hoisted(() => ({
  callback: null as ((e: string, d: unknown) => void) | null,
}));
const api = vi.hoisted(() => ({
  queryResources: vi.fn(),
}));

vi.mock("@/features/events/useEventBus", () => ({
  useEventBus: (
    _events: string[],
    callback: (e: string, d: unknown) => void,
  ) => {
    bus.callback = callback;
  },
}));

vi.mock("@/api/client", () => ({
  queryResources: (...args: unknown[]) =>
    api.queryResources(...args),
  updateResource: vi.fn(),
}));

vi.mock("@/features/api/bootstrapWait", () => ({
  waitForBootstrapWithTimeout: () =>
    Promise.resolve({ chatbots: [] }),
}));

vi.mock("../../api/chat", () => ({
  getConversationPreviews: () => Promise.resolve({}),
}));

vi.mock("react-i18next", async (importOriginal) => {
  const actual =
    await importOriginal<typeof import("react-i18next")>();
  return {
    ...actual,
    useTranslation: () => ({ t: (key: string) => key }),
  };
});

vi.mock("@/components/shared/LucideIcon", () => ({
  default: () => null,
}));

afterEach(() => {
  cleanup();
  bus.callback = null;
  api.queryResources.mockReset();
  api.queryResources.mockResolvedValue({ records: [] });
});

function fireDelta(data: unknown) {
  if (!bus.callback) throw new Error("not subscribed");
  bus.callback("resource_changed", data);
}

describe("ChatHistoryPanel delta sync", () => {
  it("subscribes to resource_changed", async () => {
    render(
      <ChatHistoryPanel
        currentChatbotId={null}
        onSelectUwu={() => {}}
      />,
    );
    await waitFor(() => expect(bus.callback).not.toBeNull());
  });

  it("reloads the roster with the deleted filter on Chatbot deltas", async () => {
    api.queryResources.mockResolvedValue({ records: [] });
    render(
      <ChatHistoryPanel
        currentChatbotId={null}
        onSelectUwu={() => {}}
      />,
    );
    await waitFor(() => expect(bus.callback).not.toBeNull());
    expect(api.queryResources).not.toHaveBeenCalled();
    fireDelta({ resource: "Chatbot", id: 7, deleted: false });
    await waitFor(() =>
      expect(api.queryResources).toHaveBeenCalledWith("Chatbot", {
        deleted: false,
      }),
    );
  });

  it("ignores other resources and malformed deltas", async () => {
    render(
      <ChatHistoryPanel
        currentChatbotId={null}
        onSelectUwu={() => {}}
      />,
    );
    await waitFor(() => expect(bus.callback).not.toBeNull());
    fireDelta({ resource: "ApplicationSettings", id: 1 });
    fireDelta(null);
    fireDelta({ nope: true });
    expect(api.queryResources).not.toHaveBeenCalled();
  });
});
