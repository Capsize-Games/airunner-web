/**
 * Browser passphrase envelope (issue #22).
 * WebCrypto PBKDF2-SHA256 (310k iterations) -> HKDF-SHA256 ("uwuchat:sync:v2")
 * -> AES-256-GCM with canonical header JSON encoded as headerB64 and bound
 * as exact AAD bytes. No custom crypto.
 */

const MAGIC = "UWCHAT1";
const KDF_NAME = "PBKDF2-SHA256";
const HKDF_INFO = "uwuchat:sync:v2";
const PBKDF2_ITERS = 310_000;
const MIN_ITERS = 100_000;
const MAX_ITERS = 2_000_000;
const SALT_BYTES = 16;
const NONCE_BYTES = 12;

function te(text: string): Uint8Array {
  return new TextEncoder().encode(text);
}

function td(bytes: Uint8Array): string {
  return new TextDecoder().decode(bytes);
}

function b64e(bytes: Uint8Array): string {
  let s = "";
  for (const b of bytes) s += String.fromCharCode(b);
  return btoa(s);
}

function b64d(raw: string): Uint8Array {
  if (typeof raw !== "string" || !raw) {
    throw new Error("sync.truncated_or_corrupt");
  }
  try {
    const s = atob(raw);
    const out = new Uint8Array(s.length);
    for (let i = 0; i < s.length; i += 1) out[i] = s.charCodeAt(i);
    return out;
  } catch {
    throw new Error("sync.truncated_or_corrupt");
  }
}

export interface EnvelopeHeader {
  exportedAt: string;
  iters: number;
  kdf: "PBKDF2-SHA256";
  magic: string;
  nonce: string;
  salt: string;
}

function buf(view: Uint8Array): BufferSource {
  return view as unknown as BufferSource;
}

function canonicalHeaderJson(header: EnvelopeHeader): string {
  const ordered: Record<string, unknown> = {};
  const keys = Object.keys(header as unknown as Record<string, unknown>).sort();
  for (const k of keys) {
    ordered[k] = (header as unknown as Record<string, unknown>)[k];
  }
  return JSON.stringify(ordered);
}

function clampIters(raw: unknown): number {
  if (typeof raw !== "number" || !Number.isFinite(raw) || raw <= 0) {
    throw new Error("sync.truncated_or_corrupt");
  }
  return Math.min(MAX_ITERS, Math.max(MIN_ITERS, Math.trunc(raw)));
}

async function deriveKey(
  pass: string,
  salt: Uint8Array,
  iterations: number,
): Promise<CryptoKey> {
  const pbkdf2Base = await globalThis.crypto.subtle.importKey(
    "raw",
    buf(te(pass)),
    "PBKDF2",
    false,
    ["deriveBits"],
  );
  const bits = await globalThis.crypto.subtle.deriveBits(
    { name: "PBKDF2", salt: buf(salt), iterations, hash: "SHA-256" },
    pbkdf2Base,
    256,
  );
  const hkdfBase = await globalThis.crypto.subtle.importKey(
    "raw",
    bits,
    "HKDF",
    false,
    ["deriveKey"],
  );
  return globalThis.crypto.subtle.deriveKey(
    {
      name: "HKDF",
      hash: "SHA-256",
      salt: buf(salt),
      info: buf(te(HKDF_INFO)),
    },
    hkdfBase,
    { name: "AES-GCM", length: 256 },
    false,
    ["encrypt", "decrypt"],
  );
}

export async function encryptBundle(
  plaintext: string,
  passphrase: string,
): Promise<string> {
  if (!passphrase) throw new Error("sync.passphrase_required");
  const salt = globalThis.crypto.getRandomValues(new Uint8Array(SALT_BYTES));
  const nonce = globalThis.crypto.getRandomValues(new Uint8Array(NONCE_BYTES));
  const header: EnvelopeHeader = {
    exportedAt: new Date().toISOString(),
    iters: PBKDF2_ITERS,
    kdf: KDF_NAME,
    magic: MAGIC,
    nonce: b64e(nonce),
    salt: b64e(salt),
  };
  const headerBytes = te(canonicalHeaderJson(header));
  const headerB64 = b64e(headerBytes);
  const key = await deriveKey(passphrase, salt, header.iters);
  const ct = await globalThis.crypto.subtle.encrypt(
    { name: "AES-GCM", iv: buf(nonce), additionalData: buf(headerBytes) },
    key,
    buf(te(plaintext)),
  );
  return JSON.stringify({
    header,
    headerB64,
    data: b64e(new Uint8Array(ct)),
  });
}

export async function decryptBundle(
  envelope: string,
  passphrase: string,
): Promise<string> {
  if (!passphrase) throw new Error("sync.passphrase_required");
  let parsed: { header?: EnvelopeHeader; headerB64?: string; data?: string };
  try {
    parsed = JSON.parse(envelope) as {
      header?: EnvelopeHeader;
      headerB64?: string;
      data?: string;
    };
  } catch {
    throw new Error("sync.truncated_or_corrupt");
  }
  if (!parsed || typeof parsed !== "object" || typeof parsed.data !== "string") {
    throw new Error("sync.truncated_or_corrupt");
  }
  let headerBytes: Uint8Array;
  let header: EnvelopeHeader;
  if (typeof parsed.headerB64 === "string") {
    headerBytes = b64d(parsed.headerB64);
    try {
      header = JSON.parse(td(headerBytes)) as EnvelopeHeader;
    } catch {
      throw new Error("sync.truncated_or_corrupt");
    }
  } else if (parsed.header && typeof parsed.header === "object") {
    header = parsed.header;
    headerBytes = te(canonicalHeaderJson(header));
  } else {
    throw new Error("sync.truncated_or_corrupt");
  }
  if (!header || typeof header !== "object" || header.magic !== MAGIC) {
    throw new Error("sync.truncated_or_corrupt");
  }
  if (header.kdf !== KDF_NAME) {
    throw new Error("sync.unsupported_kdf");
  }
  const iters = clampIters(header.iters);
  const salt = b64d(header.salt);
  const nonce = b64d(header.nonce);
  const ct = b64d(parsed.data);
  if (salt.length !== SALT_BYTES || nonce.length !== NONCE_BYTES || ct.length < 16) {
    throw new Error("sync.truncated_or_corrupt");
  }
  const key = await deriveKey(passphrase, salt, iters);
  let pt: ArrayBuffer;
  try {
    pt = await globalThis.crypto.subtle.decrypt(
      { name: "AES-GCM", iv: buf(nonce), additionalData: buf(headerBytes) },
      key,
      buf(ct),
    );
  } catch {
    throw new Error("sync.wrong_passphrase_or_tampered");
  }
  return td(new Uint8Array(pt));
}
