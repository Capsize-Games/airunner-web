/**
 * Paired Local Node loopback sync (issue #22).
 * One-time pairing code, explicit device list + revocation. Nothing
 * syncs before the user opts in. Browser side only stores the device
 * token; the node enforces paired-origin CORS + PNA server-side.
 * Transport targets strict loopback origins (never a hosted relay).
 */

export const LOCAL_NODE_DEFAULT = "http://127.0.0.1:8188";
const LOOPBACK_HOSTS = new Set(["127.0.0.1", "localhost", "::1", "[::1]"]);

export interface PairedDevice {
  id: string;
  label: string;
  pairedAt: string;
  revoked: boolean;
}

function requireCsprng(): Crypto {
  const c = typeof globalThis !== "undefined" ? globalThis.crypto : undefined;
  if (!c || typeof c.getRandomValues !== "function") {
    throw new Error("pairing.csprng_unavailable");
  }
  return c;
}

export function validateLoopbackNodeOrigin(nodeBase: string): string {
  const raw = (nodeBase || LOCAL_NODE_DEFAULT).trim();
  let parsed: URL;
  try {
    parsed = new URL(raw);
  } catch {
    throw new Error("pairing.loopback_only");
  }
  const scheme = parsed.protocol.toLowerCase();
  if (scheme !== "http:" && scheme !== "https:") {
    throw new Error("pairing.loopback_only");
  }
  if (parsed.username || parsed.password) {
    throw new Error("pairing.loopback_only");
  }
  if (!LOOPBACK_HOSTS.has(parsed.hostname.toLowerCase())) {
    throw new Error("pairing.loopback_only");
  }
  return parsed.origin;
}

export function newPairingCode(): string {
  const c = requireCsprng();
  const bytes = new Uint8Array(6);
  c.getRandomValues(bytes);
  return Array.from(bytes)
    .map((b) => (b % 36).toString(36).toUpperCase())
    .join("");
}

export function isPairingCode(value: unknown): boolean {
  return typeof value === "string" && /^[A-Z0-9]{6}$/.test(value);
}

export function revokeDevice(
  devices: PairedDevice[],
  id: string,
): PairedDevice[] {
  return devices.map((d) => (d.id === id ? { ...d, revoked: true } : d));
}

export function activeDevices(devices: PairedDevice[]): PairedDevice[] {
  return devices.filter((d) => !d.revoked);
}

export async function completePairingOnNode(
  nodeBase: string,
  code: string,
  label = "Browser",
  fetchFn: typeof fetch = fetch,
): Promise<{ deviceId: string; deviceToken: string; pairedAt: string }> {
  const origin = validateLoopbackNodeOrigin(nodeBase);
  const res = await fetchFn(`${origin}/api/v1/uwuchat/sync/pair/complete`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ code: code.trim().toUpperCase(), label }),
  });
  if (res.status === 401 || res.status === 403) {
    throw new Error("pairing.invalid_or_expired_code");
  }
  if (!res.ok) throw new Error(`pairing.complete_http_${res.status}`);
  const data = (await res.json()) as {
    device_id: string;
    device_token: string;
    paired_at: string;
  };
  return {
    deviceId: data.device_id,
    deviceToken: data.device_token,
    pairedAt: data.paired_at,
  };
}

export async function pushBundleToNode(
  nodeBase: string,
  pairingToken: string,
  bundleJson: string,
  fetchFn: typeof fetch = fetch,
): Promise<void> {
  if (!pairingToken) throw new Error("pairing.not_paired");
  const origin = validateLoopbackNodeOrigin(nodeBase);
  const res = await fetchFn(`${origin}/api/v1/uwuchat/sync/push`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-UwUChat-Device-Token": pairingToken,
    },
    body: JSON.stringify({ payload: bundleJson }),
  });
  if (res.status === 401 || res.status === 403) {
    throw new Error("pairing.revoked_or_unauthorized");
  }
  if (!res.ok) throw new Error(`pairing.push_http_${res.status}`);
}

export async function pullBundleFromNode(
  nodeBase: string,
  pairingToken: string,
  fetchFn: typeof fetch = fetch,
): Promise<{ payload: string | null; updatedAt: string | null }> {
  if (!pairingToken) throw new Error("pairing.not_paired");
  const origin = validateLoopbackNodeOrigin(nodeBase);
  const res = await fetchFn(`${origin}/api/v1/uwuchat/sync/pull`, {
    method: "GET",
    headers: { "X-UwUChat-Device-Token": pairingToken },
  });
  if (res.status === 401 || res.status === 403) {
    throw new Error("pairing.revoked_or_unauthorized");
  }
  if (!res.ok) throw new Error(`pairing.pull_http_${res.status}`);
  const data = (await res.json()) as {
    payload?: string | null;
    updated_at?: string | null;
  };
  return {
    payload: data.payload ?? null,
    updatedAt: data.updated_at ?? null,
  };
}
