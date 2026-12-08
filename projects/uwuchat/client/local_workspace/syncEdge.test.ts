// @vitest-environment node
import { webcrypto } from "node:crypto";
import { beforeAll, describe, expect, it } from "vitest";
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
} from "./pairing";

beforeAll(() => {
  if (!globalThis.crypto?.subtle) {
    (globalThis as Record<string, unknown>).crypto = webcrypto as unknown as Crypto;
  }
});

describe("syncCrypto (happy)", () => {
  it("encrypt/decrypt round-trips with header AAD", async () => {
    const env = await encryptBundle('{"a":1}', "correct horse passphrase");
    expect(env).toContain("UWCHAT1");
    expect(await decryptBundle(env, "correct horse passphrase")).toBe('{"a":1}');
  });
});

describe("syncCrypto (sad/bad)", () => {
  it("wrong passphrase fails closed with zero plaintext", async () => {
    const env = await encryptBundle("secret", "right-pass");
    await expect(decryptBundle(env, "wrong-pass")).rejects.toThrow(
      "sync.wrong_passphrase_or_tampered",
    );
  });
  it("tampered ciphertext and truncated input fail closed", async () => {
    const env = await encryptBundle("secret", "pass");
    const tampered = env.slice(0, -8) + "AAAAAAAA";
    await expect(decryptBundle(tampered, "pass")).rejects.toThrow();
    await expect(decryptBundle("{not json", "pass")).rejects.toThrow(
      "sync.truncated_or_corrupt",
    );
    await expect(decryptBundle("{}", "pass")).rejects.toThrow();
  });
  it("empty passphrase is rejected", async () => {
    await expect(encryptBundle("x", "")).rejects.toThrow("sync.passphrase_required");
  });
});

describe("characterAdapter", () => {
  it("round-trips /chat character through uwuchat.character", () => {
    const bundle = chatToPortable({ id: "char-9", name: "UwU", systemPrompt: "hi" }, "r".repeat(1) + "1");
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
  it("issues verifiable one-time codes and revokes devices", () => {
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
  it("blocks unpaired, revoked, and non-loopback pushes", async () => {
    await expect(pushBundleToNode("http://127.0.0.1:8188", "", "{}")).rejects.toThrow("pairing.not_paired");
    await expect(
      pushBundleToNode("https://relay.example.com", "tok", "{}"),
    ).rejects.toThrow("pairing.loopback_only");
    const denied = (async () =>
      new Response("no", { status: 401 })) as unknown as typeof fetch;
    await expect(pushBundleToNode("http://127.0.0.1:8188", "tok", "{}", denied)).rejects.toThrow(
      "pairing.revoked_or_unauthorized",
    );
  });
});
