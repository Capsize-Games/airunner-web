/**
 * Safari 15 / non-secure-context safe UUIDv4 helper.
 *
 * `crypto.randomUUID()` is missing on Safari < 15.4 and on plain-HTTP LAN
 * origins (non-secure contexts may lack `crypto` entirely), so every ID
 * minted by `/chat` goes through `crypto.getRandomValues` with a Math.random
 * fallback instead.
 */
export function uuidv4(): string {
  const bytes = new Uint8Array(16);
  const rng = pickRng();
  rng(bytes);
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  return toHex(bytes);
}

function pickRng(): (target: Uint8Array<ArrayBuffer>) => void {
  try {
    const cryptoObj =
      typeof globalThis !== "undefined"
        ? (globalThis as { crypto?: Crypto }).crypto
        : undefined;
    if (cryptoObj && typeof cryptoObj.getRandomValues === "function") {
      return (target: Uint8Array<ArrayBuffer>) => {
        cryptoObj.getRandomValues(target);
      };
    }
  } catch {
    // Fall through to the Math.random fallback below.
  }
  return (target: Uint8Array<ArrayBuffer>) => {
    for (let i = 0; i < target.length; i += 1) {
      target[i] = Math.floor(Math.random() * 256);
    }
  };
}

function toHex(bytes: Uint8Array<ArrayBuffer>): string {
  let out = "";
  for (let i = 0; i < bytes.length; i += 1) {
    const hex = bytes[i].toString(16).padStart(2, "0");
    if (i === 4 || i === 6 || i === 8 || i === 10) out += "-";
    out += hex;
  }
  return out;
}

const UUID_RE =
  /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

export function isUuid(value: unknown): value is string {
  return typeof value === "string" && UUID_RE.test(value);
}
