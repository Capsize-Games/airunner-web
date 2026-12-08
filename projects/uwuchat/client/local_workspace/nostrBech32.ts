const CHARSET = "qpzry9x8gf2tvdw0s3jn54khce6mua7l";
const GEN = [0x3b6a57b2, 0x26508e6d, 0x1ea119fa, 0x3d4233dd, 0x2a1462b3];
const HEX_RE = /^[0-9a-fA-F]{64}$/;

function polymod(values: number[]): number {
  let chk = 1;
  for (const v of values) {
    const top = chk >>> 25;
    chk = ((chk & 0x1ffffff) << 5) ^ v;
    for (let i = 0; i < 5; i += 1) {
      if ((top >>> i) & 1) chk ^= GEN[i];
    }
  }
  return chk;
}

function hrpExpand(hrp: string): number[] {
  const out: number[] = [];
  for (let i = 0; i < hrp.length; i += 1) out.push(hrp.charCodeAt(i) >> 5);
  out.push(0);
  for (let i = 0; i < hrp.length; i += 1) out.push(hrp.charCodeAt(i) & 31);
  return out;
}

function createChecksum(hrp: string, data: number[]): number[] {
  const mod = polymod([...hrpExpand(hrp), ...data, 0, 0, 0, 0, 0, 0]) ^ 1;
  const ret: number[] = [];
  for (let p = 0; p < 6; p += 1) ret.push((mod >>> (5 * (5 - p))) & 31);
  return ret;
}

function convertBits(
  data: number[],
  fromBits: number,
  toBits: number,
  pad: boolean,
): number[] {
  let acc = 0;
  let bits = 0;
  const maxv = (1 << toBits) - 1;
  const out: number[] = [];
  for (const value of data) {
    if (value < 0 || value >> fromBits !== 0) {
      throw new Error("Invalid Nostr Bech32 data.");
    }
    acc = (acc << fromBits) | value;
    bits += fromBits;
    while (bits >= toBits) {
      bits -= toBits;
      out.push((acc >>> bits) & maxv);
    }
  }
  if (pad) {
    if (bits > 0) out.push((acc << (toBits - bits)) & maxv);
  } else if (bits >= fromBits || ((acc << (toBits - bits)) & maxv) !== 0) {
    throw new Error("Invalid Nostr Bech32 padding.");
  }
  return out;
}

function assertNotNsec(value: string): void {
  if (value.toLowerCase().startsWith("nsec1")) {
    throw new Error("Private Nostr keys (nsec) must never be entered here.");
  }
}

export function hexToNpub(hex: string): string {
  const clean = (hex || "").trim().toLowerCase();
  assertNotNsec(clean);
  if (!HEX_RE.test(clean)) {
    throw new Error("Expected a 64-character hex Nostr public key.");
  }
  const bytes: number[] = [];
  for (let i = 0; i < 64; i += 2) {
    bytes.push(Number.parseInt(clean.slice(i, i + 2), 16));
  }
  const words = convertBits(bytes, 8, 5, true);
  const combined = [...words, ...createChecksum("npub", words)];
  return `npub1${combined.map((w) => CHARSET[w]).join("")}`;
}

export function npubToHex(npub: string): string {
  const raw = (npub || "").trim();
  assertNotNsec(raw);
  if (raw !== raw.toLowerCase() && raw !== raw.toUpperCase()) {
    throw new Error("Mixed-case Nostr npub is invalid.");
  }
  const lower = raw.toLowerCase();
  const pos = lower.lastIndexOf("1");
  if (pos < 1 || pos + 7 > lower.length || lower.slice(0, pos) !== "npub") {
    throw new Error("Expected a valid npub1... public key.");
  }
  const data: number[] = [];
  for (let i = pos + 1; i < lower.length; i += 1) {
    const idx = CHARSET.indexOf(lower[i]);
    if (idx === -1) throw new Error("Invalid character in npub.");
    data.push(idx);
  }
  if (polymod([...hrpExpand("npub"), ...data]) !== 1) {
    throw new Error("Invalid npub checksum.");
  }
  const bytes = convertBits(data.slice(0, -6), 5, 8, false);
  if (bytes.length !== 32) {
    throw new Error("Decoded npub must be 32 bytes.");
  }
  return bytes.map((b) => b.toString(16).padStart(2, "0")).join("");
}

export function normalizeNostrPubkey(input: string): { hex: string; npub: string } {
  const trimmed = (input || "").trim();
  assertNotNsec(trimmed);
  if (trimmed.toLowerCase().startsWith("npub1")) {
    const hex = npubToHex(trimmed);
    return { hex, npub: hexToNpub(hex) };
  }
  const npub = hexToNpub(trimmed);
  return { hex: trimmed.toLowerCase(), npub };
}
