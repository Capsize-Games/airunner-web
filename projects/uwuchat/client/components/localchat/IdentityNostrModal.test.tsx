// @vitest-environment jsdom
import "fake-indexeddb/auto";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "../../i18n";
import * as capsizeOidc from "../../auth/capsizeOidc";
import * as useAuthMod from "../../hooks/useAuth";
import * as useLocalNodeMod from "../../hooks/useLocalNode";
import * as nostrRelay from "../../local_workspace/nostrRelay";
import ClientKeysSection from "../settings/sections/ClientKeysSection";
import IdentityNostrModal from "./IdentityNostrModal";
import LocalChatWorkspace from "./LocalChatWorkspace";

const VECTOR_HEX = "3bf0c63fcb93463407af97a5e5ee64fa883d107ef9e558472c4eb9aaaefa459d";
const VECTOR_NPUB = "npub180cvv07tjdrrgpa0j7j7tmnyl2yr6yr7l8j4s3evf6u64th6gkwsyjh6w6";
const SAMPLE_NSEC = "nsec1vl029mgpspedva04g90vltkh6fvh240zqtv9k0t9af8935ke9laqsnlfe5";

describe("IdentityNostrModal", () => {
  beforeEach(async () => {
    window.localStorage.clear();
    window.sessionStorage.clear();
    Element.prototype.scrollIntoView = vi.fn();
    await i18n.changeLanguage("en");
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    delete (window as { nostr?: unknown }).nostr;
  });

  it("happy: connects NIP-07, links Capsize Social, publishes note, and loads feed", async () => {
    window.localStorage.setItem("airunner_access_token", "tok");
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        if (url === "/api/v1/auth/capsize/config") {
          return new Response(JSON.stringify({ enabled: true, issuer: "https://id.example.org", client_id: "uwu", audience: "uwu" }), { status: 200 });
        }
        if (url === "https://social.example.org/api/social/nostr-link" && init?.method === "POST") {
          return new Response(JSON.stringify({ nostr_pubkey: VECTOR_HEX, created_at: "2026-12-08T00:00:00Z" }), { status: 201 });
        }
        return new Response("{}", { status: 404 });
      }),
    );
    (window as { nostr?: unknown }).nostr = {
      getPublicKey: vi.fn(async () => VECTOR_HEX),
      signEvent: vi.fn(async (ev: Record<string, unknown>) => ({
        ...ev,
        id: "a".repeat(64),
        pubkey: VECTOR_HEX,
        sig: "b".repeat(128),
      })),
    };
    vi.spyOn(nostrRelay, "publishEventToRelays").mockResolvedValue([
      { relay: "wss://nos.lol", ok: true, message: "" },
    ]);
    vi.spyOn(nostrRelay, "fetchAuthorNotes").mockResolvedValue([
      { id: "1".repeat(64), pubkey: VECTOR_HEX, created_at: 1700000000, kind: 1, tags: [], content: "Hello public feed", sig: "c".repeat(128) },
    ]);

    const user = userEvent.setup();
    render(<IdentityNostrModal onClose={vi.fn()} />);

    await user.click(screen.getByRole("button", { name: /Connect NIP-07 Signer/i }));
    expect(await screen.findByText(/NIP-07 signer connected/i)).toBeDefined();

    await user.type(screen.getByPlaceholderText("https://social.example.org"), "https://social.example.org");
    await user.click(screen.getByRole("button", { name: /Link Nostr key to Capsize Social/i }));
    expect(await screen.findByText(/Linked Nostr key with Capsize Social/i)).toBeDefined();

    await user.type(screen.getByPlaceholderText(/Write a public note/i), "Public note");
    await user.click(screen.getByRole("button", { name: /Sign & Publish Note/i }));
    expect(await screen.findByText(/Published signed note to 1 relay/i)).toBeDefined();

    await user.click(screen.getByRole("button", { name: /Load Recent Notes/i }));
    expect(await screen.findByText("Hello public feed")).toBeDefined();

    await user.click(screen.getByRole("button", { name: /^Disconnect$/i }));
    expect(window.localStorage.getItem("airunner_access_token")).toBeNull();
  });

  it("sad/bad: handles missing NIP-07, unavailable Capsize, and rejects nsec and remote ws://", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(JSON.stringify({ enabled: false, issuer: "", client_id: "", audience: "" }), { status: 200 })),
    );
    const user = userEvent.setup();
    render(<IdentityNostrModal onClose={vi.fn()} />);

    await waitFor(() => {
      expect(screen.getByText(/No Capsize Identity server configured/i)).toBeDefined();
    });

    await user.click(screen.getByRole("button", { name: /Connect NIP-07 Signer/i }));
    expect(screen.getByText(/No NIP-07 browser extension detected/i)).toBeDefined();

    const input = screen.getByPlaceholderText("npub1...");
    await user.type(input, SAMPLE_NSEC);
    await user.click(screen.getByRole("button", { name: /Attach npub/i }));
    expect(screen.getByText(/Enter a valid npub1/i)).toBeDefined();
    expect(window.localStorage.getItem("uwuchat_nostr_state_v1")).toBeNull();

    await user.clear(input);
    await user.type(input, VECTOR_NPUB);
    await user.click(screen.getByRole("button", { name: /Attach npub/i }));
    expect(screen.getByText(/Read-only Nostr key attached/i)).toBeDefined();

    const relayBox = screen.getByLabelText(/Nostr relays/i);
    await user.clear(relayBox);
    await user.type(relayBox, "ws://evil.example.com");
    await user.click(screen.getByRole("button", { name: /Save Relays/i }));
    expect(screen.getByText(/Relays must use wss:\/\//i)).toBeDefined();

    await user.type(screen.getByPlaceholderText(/Write a public note/i), "Should fail");
    await user.click(screen.getByRole("button", { name: /Sign & Publish Note/i }));
    expect(screen.getByText(/requires an active NIP-07/i)).toBeDefined();
  });

  it("happy: starts Capsize OIDC sign-in with returnTo=/chat", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(JSON.stringify({ enabled: true, issuer: "https://id.example.org", client_id: "uwu", audience: "uwu" }), { status: 200 })),
    );
    const startSpy = vi.spyOn(capsizeOidc, "startCapsizeAuth").mockResolvedValue(undefined);
    const user = userEvent.setup();
    render(<IdentityNostrModal onClose={vi.fn()} />);

    const btn = await screen.findByRole("button", { name: /Sign in with Capsize/i });
    await waitFor(() => expect((btn as HTMLButtonElement).disabled).toBe(false));
    await user.click(btn);
    expect(startSpy).toHaveBeenCalledWith("login", { returnTo: "/chat" });
  });

  it("happy: opens IdentityNostrModal from LocalChatWorkspace header Identity button", async () => {
    window.localStorage.setItem(
      "uwuchat_local_v1_consent",
      JSON.stringify({ accepted: true, acceptedAt: "2026-12-08T00:00:00Z", ageConfirmed18Plus: true, aiDisclosureConfirmed: true }),
    );
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(JSON.stringify({ enabled: false, issuer: "", client_id: "", audience: "" }), { status: 200 })),
    );
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <LocalChatWorkspace />
      </MemoryRouter>,
    );
    await user.click(screen.getByRole("button", { name: /^Identity$/i }));
    expect(await screen.findByRole("dialog", { name: /Capsize Identity & Nostr/i })).toBeDefined();
    await user.click(screen.getByRole("button", { name: /^Close$/i }));
    expect(screen.queryByRole("dialog", { name: /Capsize Identity & Nostr/i })).toBeNull();
  });

  it("happy/sad/bad: ClientKeysSection migrates, rewraps, recovers, and hides on 404", async () => {
    const acceptTokens = vi.fn(async () => {});
    vi.spyOn(useAuthMod, "useAuth").mockReturnValue({
      user: { id: 1, email: "a@b.c", username: "u" },
      accessToken: "uwu-tok",
      isAuthenticated: true,
      isCheckingAuth: false,
      isLoggingIn: false,
      login: vi.fn(),
      acceptTokens,
      register: vi.fn(),
      logout: vi.fn(),
      deleteAccount: vi.fn(),
    });
    vi.spyOn(useLocalNodeMod, "useLocalNode").mockReturnValue(true);

    let migrated = false;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (url.endsWith("/status")) {
          return new Response(JSON.stringify({ migrated, migrated_at: null }), { status: 200 });
        }
        if (url.endsWith("/migrate")) {
          migrated = true;
          return new Response(JSON.stringify({ migrated: true, access_token: "a2", refresh_token: "r2" }), { status: 200 });
        }
        if (url.endsWith("/recover")) {
          return new Response(JSON.stringify({ detail: "Secret is incorrect" }), { status: 400 });
        }
        return new Response("Not found", { status: 404 });
      }),
    );

    const user = userEvent.setup();
    render(<ClientKeysSection />);
    expect(await screen.findByText(/Legacy key format detected/i)).toBeDefined();

    await user.type(screen.getByLabelText(/Current passphrase or password/i), "old-pass");
    await user.type(screen.getByLabelText(/New unlock passphrase/i), "new-unlock-pass-123");
    await user.type(screen.getByLabelText(/Recovery key/i), "rec-secret-123");
    await user.click(screen.getByRole("button", { name: /Enable dedicated unlock passphrase/i }));

    expect(await screen.findByText(/Encryption key upgraded/i)).toBeDefined();
    expect(acceptTokens).toHaveBeenCalledWith("a2", "r2");

    // Switch to recover and surface 400 error safely.
    const recoverTabs = screen.getAllByRole("button", { name: /Recover with recovery key/i });
    await user.click(recoverTabs[0]);
    await user.type(screen.getByLabelText(/New unlock passphrase/i), "newer-pass-123");
    await user.type(screen.getByLabelText(/Recovery key/i), "wrong-rec");
    const submitBtns = screen.getAllByRole("button", { name: /Recover with recovery key/i });
    await user.click(submitBtns[submitBtns.length - 1]);
    expect(await screen.findByRole("alert")).toBeDefined();
  });
});
