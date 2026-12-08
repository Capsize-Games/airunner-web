// @vitest-environment node
import { webcrypto } from "node:crypto";
import { beforeAll, describe, expect, it, vi } from "vitest";
import { decryptBundle, encryptBundle } from "./syncCrypto";
import {
  chatToPortable,
  isReadableBackupVersion,
  portableToChat,
} from "./characterAdapter";
import {
  activeDevices,
  isPairingCode,
  newPairingCode,
  pushBundleToNode,
  revokeDevice,
  validateLoopbackNodeOrigin,
} from "./pairing";

beforeAll(() => {
  if (!globalThis.crypto?.subtle) {
    (globalThis as Record<string, unknown>).crypto = webcrypto as unknown as Crypto;
  }
});

describe("syncCrypto (happy)", () => {
  it("encrypt/decrypt round-trips via PBKDF2 -> HKDF -> AES-GCM with headerB64 AAD", async () => {
    const env = await encryptBundle('{"a":1}', "correct horse passphrase");
    const parsed = JSON.parse(env) as {
      header: Record<string, unknown>;
      headerB64: string;
      data: string;
    };
    expect(parsed.header.magic).toBe("UWCHAT1");
    expect(typeof parsed.headerB64).toBe("string");
    expect(await decryptBundle(env, "correct horse passphrase")).toBe('{"a":1}');

    // Reordering outer JSON keys does not break decrypt because headerB64 AAD is exact.
    const reordered = JSON.stringify({
      data: parsed.data,
      headerB64: parsed.headerB64,
      header: { salt: parsed.header.salt, magic: "UWCHAT1" },
    });
    expect(await decryptBundle(reordered, "correct horse passphrase")).toBe('{"a":1}');
  });
});

describe("syncCrypto (sad/bad)", () => {
  it("wrong passphrase fails closed with zero plaintext", async () => {
    const env = await encryptBundle("secret", "right-pass");
    await expect(decryptBundle(env, "wrong-pass")).rejects.toThrow(
      "sync.wrong_passphrase_or_tampered",
    );
  });

  it("tampered ciphertext, bad base64, wrong salt/nonce len, and truncated input fail closed", async () => {
    const env = await encryptBundle("secret", "pass");
    const tampered = env.slice(0, -8) + "AAAAAAAA";
    await expect(decryptBundle(tampered, "pass")).rejects.toThrow();
    await expect(decryptBundle("{not json", "pass")).rejects.toThrow(
      "sync.truncated_or_corrupt",
    );
    await expect(decryptBundle("{}", "pass")).rejects.toThrow(
      "sync.truncated_or_corrupt",
    );

    const badB64 = JSON.stringify({ headerB64: "!!!not-base64!!!", data: "AAAA" });
    await expect(decryptBundle(badB64, "pass")).rejects.toThrow(
      "sync.truncated_or_corrupt",
    );

    const shortSaltHeader = btoa(
      JSON.stringify({
        exportedAt: "2026-12-08T00:00:00Z",
        iters: 310000,
        kdf: "PBKDF2-SHA256",
        magic: "UWCHAT1",
        nonce: btoa("123456789012"),
        salt: btoa("short"),
      }),
    );
    await expect(
      decryptBundle(JSON.stringify({ headerB64: shortSaltHeader, data: "AAAAAAAAAAAAAAAAAAAAAA==" }), "pass"),
    ).rejects.toThrow("sync.truncated_or_corrupt");
  });

  it("empty passphrase is rejected", async () => {
    await expect(encryptBundle("x", "")).rejects.toThrow("sync.passphrase_required");
  });
});

describe("characterAdapter", () => {
  it("round-trips /chat character through uwuchat.character", () => {
    const bundle = chatToPortable({ id: "char-9", name: "UwU", systemPrompt: "hi" }, "r1");
    expect(bundle.format).toBe("uwuchat.character");
    const back = portableToChat(bundle);
    expect(back.id).toBe("char-9");
    expect(back.name).toBe("UwU");
  });
  it("rejects foreign formats instead of misreading them", () => {
    expect(() =>
      portableToChat({ format: "AIRBKP1" } as unknown as Parameters<typeof portableToChat>[0]),
    ).toThrow("adapter.unsupported_format");
  });
  it("v1 and v2 backups stay readable", () => {
    expect(isReadableBackupVersion(1)).toBe(true);
    expect(isReadableBackupVersion(2)).toBe(true);
    expect(isReadableBackupVersion(3)).toBe(false);
  });
});

describe("pairing", () => {
  it("issues verifiable one-time codes via CSPRNG and revokes devices", () => {
    const code = newPairingCode();
    expect(isPairingCode(code)).toBe(true);
    expect(isPairingCode("nope")).toBe(false);
    const devices = [
      { id: "a", label: "A", pairedAt: "2026-12-08T00:00:00Z", revoked: false },
      { id: "b", label: "B", pairedAt: "2026-12-08T00:00:00Z", revoked: false },
    ];
    const after = revokeDevice(devices, "a");
    expect(activeDevices(after).map((d) => d.id)).toEqual(["b"]);
  });

  it("throws when CSPRNG is missing (no Math.random fallback)", () => {
    const orig = globalThis.crypto;
    vi.stubGlobal("crypto", undefined);
    try {
      expect(() => newPairingCode()).toThrow("pairing.csprng_unavailable");
    } finally {
      vi.stubGlobal("crypto", orig);
    }
  });

  it("blocks unpaired, revoked, prefix-spoofed loopback, and non-loopback pushes", async () => {
    expect(validateLoopbackNodeOrigin("http://[::1]:8188")).toBe("http://[::1]:8188");
    expect(() => validateLoopbackNodeOrigin("http://127.0.0.1.evil.com:8188")).toThrow(
      "pairing.loopback_only",
    );
    expect(() => validateLoopbackNodeOrigin("http://localhost.evil.com:8188")).toThrow(
      "pairing.loopback_only",
    );
    await expect(pushBundleToNode("http://127.0.0.1:8188", "", "{}")).rejects.toThrow(
      "pairing.not_paired",
    );
    await expect(
      pushBundleToNode("https://relay.example.com", "tok", "{}"),
    ).rejects.toThrow("pairing.loopback_only");
    const denied = (async () =>
      new Response("no", { status: 401 })) as unknown as typeof fetch;
    await expect(
      pushBundleToNode("http://127.0.0.1:8188", "tok", "{}", denied),
    ).rejects.toThrow("pairing.revoked_or_unauthorized");
  });
});
