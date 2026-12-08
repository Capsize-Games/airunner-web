// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  clearCapsizeReturnTo,
  getCapsizeReturnTo,
} from "../auth/capsizeOidc";
import { buildSocialUrl, SERVICES_BY_KEY } from "../data/socialLinks";
import { hexToNpub, normalizeNostrPubkey, npubToHex } from "./nostrBech32";
import {
  attachReadonlyNpub,
  buildNip98Header,
  buildSignedTextNote,
  clearNostrState,
  connectNip07,
  hasNip07Signer,
  loadNostrState,
  NOSTR_STATE_STORAGE_KEY,
  saveNostrState,
  type SignedNostrEvent,
  type WindowNostr,
} from "./nostrIdentity";
import {
  fetchFeedViaCapsizeSocial,
  getCapsizeSocialNostrLink,
  linkNostrToCapsizeSocial,
  publishViaCapsizeSocial,
  unlinkNostrFromCapsizeSocial,
  validateSocialOrigin,
} from "./nostrSocialClient";

// Official NIP-19 test vector:
const VECTOR_HEX = "3bf0c63fcb93463407af97a5e5ee64fa883d107ef9e558472c4eb9aaaefa459d";
const VECTOR_NPUB = "npub180cvv07tjdrrgpa0j7j7tmnyl2yr6yr7l8j4s3evf6u64th6gkwsyjh6w6";
const SAMPLE_NSEC = "nsec1vl029mgpspedva04g90vltkh6fvh240zqtv9k0t9af8935ke9laqsnlfe5";

function makeSigner(pubkey = VECTOR_HEX): WindowNostr {
  return {
    getPublicKey: vi.fn(async () => pubkey),
    signEvent: vi.fn(async (ev) => ({
      ...ev,
      id: "a".repeat(64),
      pubkey,
      sig: "b".repeat(128),
    })),
  };
}

describe("nostrBech32 + nostrIdentity + nostrSocialClient", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    delete (window as { nostr?: WindowNostr }).nostr;
  });

  it("happy: converts NIP-19 npub/hex round-trip and normalizes both formats", () => {
    expect(hexToNpub(VECTOR_HEX)).toBe(VECTOR_NPUB);
    expect(npubToHex(VECTOR_NPUB)).toBe(VECTOR_HEX);
    expect(normalizeNostrPubkey(VECTOR_HEX.toUpperCase())).toEqual({
      hex: VECTOR_HEX,
      npub: VECTOR_NPUB,
    });
    expect(normalizeNostrPubkey(VECTOR_NPUB)).toEqual({
      hex: VECTOR_HEX,
      npub: VECTOR_NPUB,
    });
  });

  it("sad/bad: rejects nsec private keys, bad checksums, mixed case, and short hex", () => {
    expect(() => npubToHex(SAMPLE_NSEC)).toThrow(/nsec/i);
    expect(() => normalizeNostrPubkey(SAMPLE_NSEC)).toThrow(/nsec/i);
    expect(() => hexToNpub("abcd")).toThrow();
    const badChecksum = `${VECTOR_NPUB.slice(0, -1)}q`;
    expect(() => npubToHex(badChecksum)).toThrow(/checksum/i);
    expect(() => npubToHex(VECTOR_NPUB.replace("npub", "Npub"))).toThrow(/Mixed-case/i);
    expect(() => npubToHex("note180cvv07tjdrrgpa0j7j7tmnyl2yr6yr7l8j4s3evf6u64th6gkwsyjh6w6")).toThrow();
  });

  it("happy: connects NIP-07, attaches readonly npub, persists public state, and signs NIP-98/NIP-01", async () => {
    expect(hasNip07Signer()).toBe(false);
    const signer = makeSigner();
    (window as { nostr?: WindowNostr }).nostr = signer;
    expect(hasNip07Signer()).toBe(true);

    const profile = await connectNip07();
    expect(profile).toEqual({ pubkey: VECTOR_HEX, npub: VECTOR_NPUB, mode: "nip07" });

    const ro = attachReadonlyNpub(VECTOR_NPUB);
    expect(ro).toEqual({ pubkey: VECTOR_HEX, npub: VECTOR_NPUB, mode: "readonly" });

    saveNostrState({
      ...profile,
      relays: ["wss://nos.lol"],
      socialOrigin: "https://social.example.org",
    });
    expect(loadNostrState()).toEqual({
      pubkey: VECTOR_HEX,
      npub: VECTOR_NPUB,
      mode: "nip07",
      relays: ["wss://nos.lol"],
      socialOrigin: "https://social.example.org",
    });

    const header = await buildNip98Header({
      url: "https://social.example.org/api/social/nostr-link",
      method: "post",
      body: "{}",
      signer,
    });
    expect(header.startsWith("Nostr ")).toBe(true);
    const parsed = JSON.parse(atob(header.slice(6))) as SignedNostrEvent;
    expect(parsed.kind).toBe(27235);
    expect(parsed.tags.find((t) => t[0] === "u")?.[1]).toBe(
      "https://social.example.org/api/social/nostr-link",
    );
    expect(parsed.tags.find((t) => t[0] === "method")?.[1]).toBe("POST");
    expect(parsed.tags.find((t) => t[0] === "payload")?.[1]).toMatch(/^[0-9a-f]{64}$/);

    const note = await buildSignedTextNote("Hello Nostr", [["t", "uwuchat"]], signer);
    expect(note.kind).toBe(1);
    expect(note.content).toBe("Hello Nostr");

    clearNostrState();
    expect(loadNostrState()).toBeNull();
  });

  it("sad/bad: rejects missing NIP-07, empty notes, and nsec in localStorage", async () => {
    await expect(connectNip07()).rejects.toThrow(/NIP-07/i);
    const signer = makeSigner();
    await expect(buildSignedTextNote("   ", [], signer)).rejects.toThrow(/empty/i);
    window.localStorage.setItem(
      NOSTR_STATE_STORAGE_KEY,
      JSON.stringify({ pubkey: VECTOR_HEX, npub: VECTOR_NPUB, mode: "nip07", nsec: SAMPLE_NSEC }),
    );
    expect(loadNostrState()).toBeNull();
  });

  it("happy/sad/bad: calls capsize-social nostr-link and nostr-relay endpoints and validates origins", async () => {
    const signer = makeSigner();
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      if (url === "https://social.example.org/api/social/nostr-link" && init?.method === "POST") {
        const headers = init.headers as Record<string, string>;
        expect(headers.Authorization).toBe("Bearer oidc-tok");
        expect(headers["X-Nostr-Proof"]).toMatch(/^Nostr /);
        return new Response(JSON.stringify({ nostr_pubkey: VECTOR_HEX, created_at: "2026-12-08T00:00:00Z" }), { status: 201 });
      }
      if (url === "https://social.example.org/api/social/nostr-link" && !init?.method) {
        return new Response("Not found", { status: 404 });
      }
      if (url === "https://social.example.org/api/social/nostr-link" && init?.method === "DELETE") {
        return new Response(null, { status: 204 });
      }
      if (url === "https://social.example.org/api/nostr-relay/publish") {
        return new Response(JSON.stringify({ event_id: "a".repeat(64), results: [{ relay: "wss://nos.lol", accepted: true }] }), { status: 202 });
      }
      if (url.startsWith("https://social.example.org/api/nostr-relay/feed")) {
        return new Response(JSON.stringify({ events: [], errors: [] }), { status: 200 });
      }
      return new Response("err", { status: 500 });
    });
    vi.stubGlobal("fetch", fetchMock);

    const linked = await linkNostrToCapsizeSocial({
      socialOrigin: "https://social.example.org/",
      accessToken: "oidc-tok",
      signer,
    });
    expect(linked.nostr_pubkey).toBe(VECTOR_HEX);

    expect(await getCapsizeSocialNostrLink({ socialOrigin: "https://social.example.org", accessToken: "oidc-tok" })).toBeNull();
    await unlinkNostrFromCapsizeSocial({ socialOrigin: "https://social.example.org", accessToken: "oidc-tok" });

    const note = await buildSignedTextNote("Public test", [], signer);
    const pub = await publishViaCapsizeSocial({ socialOrigin: "https://social.example.org", apiKey: "k", event: note });
    expect(pub.results[0].accepted).toBe(true);

    const feed = await fetchFeedViaCapsizeSocial({ socialOrigin: "https://social.example.org", authors: [VECTOR_HEX], limit: 10 });
    expect(feed.events).toEqual([]);

    expect(validateSocialOrigin("http://127.0.0.1:8000/foo")).toBe("http://127.0.0.1:8000");
    expect(() => validateSocialOrigin("http://social.example.org")).toThrow(/https/i);
    expect(() => validateSocialOrigin("https://user:pw@social.example.org")).toThrow(/credentials/i);
    expect(() => validateSocialOrigin("javascript:alert(1)")).toThrow();
  });

  it("supports nostr npub profile links in socialLinks registry", () => {
    const nostr = SERVICES_BY_KEY.nostr;
    expect(nostr).toBeDefined();
    expect(buildSocialUrl(nostr, VECTOR_NPUB)).toBe(`https://njump.me/${VECTOR_NPUB}`);
    expect(buildSocialUrl(nostr, `nostr:${VECTOR_NPUB}`)).toBe(`https://njump.me/${VECTOR_NPUB}`);
  });

  it("reads, validates, and clears capsize returnTo in sessionStorage", () => {
    window.sessionStorage.clear();
    expect(getCapsizeReturnTo()).toBe("/");
    window.sessionStorage.setItem("uwuchat_capsize_return_to", "/chat?foo=1");
    expect(getCapsizeReturnTo()).toBe("/chat?foo=1");
    window.sessionStorage.setItem("uwuchat_capsize_return_to", "//evil.example.com");
    expect(getCapsizeReturnTo()).toBe("/");
    clearCapsizeReturnTo();
    expect(window.sessionStorage.getItem("uwuchat_capsize_return_to")).toBeNull();
  });
});
