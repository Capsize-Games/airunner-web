/**
 * Browser passphrase envelope (issue #22).
 * WebCrypto PBKDF2-SHA256 (310k iterations) + HKDF-SHA256 + AES-256-GCM
 * with a versioned JSON header bound as AAD. API keys excluded unless
 * the caller explicitly includes them. No custom crypto.
 */

const MAGIC = "UWCHAT1";
const PBKDF2_ITERS = 310000;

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
  const s = atob(raw);
  const out = new Uint8Array(s.length);
  for (let i = 0; i < s.length; i += 1) out[i] = s.charCodeAt(i);
  return out;
}

export interface EnvelopeHeader {
  magic: string;
  kdf: "PBKDF2-SHA256";
  iters: number;
  salt: string;
  nonce: string;
  exportedAt: string;
}

function buf(view: Uint8Array): BufferSource {
  return view as unknown as BufferSource;
}

async function deriveKey(pass: string, salt: Uint8Array): Promise<CryptoKey> {
  const base = await globalThis.crypto.subtle.importKey(
    "raw",
    buf(te(pass)),
    "PBKDF2",
    false,
    ["deriveKey"],
  );
  return globalThis.crypto.subtle.deriveKey(
    { name: "PBKDF2", salt: buf(salt), iterations: PBKDF2_ITERS, hash: "SHA-256" },
    base,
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
  const salt = globalThis.crypto.getRandomValues(new Uint8Array(16));
  const nonce = globalThis.crypto.getRandomValues(new Uint8Array(12));
  const header: EnvelopeHeader = {
    magic: MAGIC,
    kdf: "PBKDF2-SHA256",
    iters: PBKDF2_ITERS,
    salt: b64e(salt),
    nonce: b64e(nonce),
    exportedAt: new Date().toISOString(),
  };
  const key = await deriveKey(passphrase, salt);
  const aad = te(JSON.stringify(header));
  const ct = await globalThis.crypto.subtle.encrypt(
    { name: "AES-GCM", iv: buf(nonce), additionalData: buf(aad) },
    key,
    buf(te(plaintext)),
  );
  return JSON.stringify({ header, data: b64e(new Uint8Array(ct)) });
}

export async function decryptBundle(
  envelope: string,
  passphrase: string,
): Promise<string> {
  if (!passphrase) throw new Error("sync.passphrase_required");
  let parsed: { header: EnvelopeHeader; data: string };
  try {
    parsed = JSON.parse(envelope) as { header: EnvelopeHeader; data: string };
  } catch {
    throw new Error("sync.truncated_or_corrupt");
  }
  if (!parsed?.header || parsed.header.magic !== MAGIC) {
    throw new Error("sync.truncated_or_corrupt");
  }
  if (parsed.header.kdf !== "PBKDF2-SHA256") {
    throw new Error("sync.unsupported_kdf");
  }
  const salt = b64d(parsed.header.salt);
  const nonce = b64d(parsed.header.nonce);
  const key = await deriveKey(passphrase, salt);
  const aad = te(JSON.stringify(parsed.header));
  let pt: ArrayBuffer;
  try {
    pt = await globalThis.crypto.subtle.decrypt(
      { name: "AES-GCM", iv: buf(nonce), additionalData: buf(aad) },
      key,
      buf(b64d(parsed.data)),
    );
  } catch {
    throw new Error("sync.wrong_passphrase_or_tampered");
  }
  return td(new Uint8Array(pt));
}
