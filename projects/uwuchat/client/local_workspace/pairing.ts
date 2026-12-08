/**
 * Paired Local Node loopback sync (issue #22).
 * One-time pairing code, explicit device list + revocation. Nothing
 * syncs before the user opts in. Browser side only stores the pairing
 * token; the node enforces paired-origin CORS + PNA server-side.
 * Transport here targets http://127.0.0.1:8188 (never a hosted relay).
 */

export const LOCAL_NODE_DEFAULT = "http://127.0.0.1:8188";

export interface PairedDevice {
  id: string;
  label: string;
  pairedAt: string;
  revoked: boolean;
}

export function newPairingCode(): string {
  const bytes = new Uint8Array(6);
  const c = globalThis.crypto;
  if (c && typeof c.getRandomValues === "function") {
    c.getRandomValues(bytes);
  } else {
    for (let i = 0; i < 6; i += 1) bytes[i] = Math.floor(Math.random() * 256);
  }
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

export async function pushBundleToNode(
  nodeBase: string,
  pairingToken: string,
  bundleJson: string,
  fetchFn: typeof fetch = fetch,
): Promise<void> {
  if (!pairingToken) throw new Error("pairing.not_paired");
  const base = (nodeBase || LOCAL_NODE_DEFAULT).replace(/\/+$/, "");
  if (!base.startsWith("http://127.0.0.1") && !base.startsWith("http://localhost")) {
    throw new Error("pairing.loopback_only");
  }
  const res = await fetchFn(`${base}/api/v1/sync/push`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${pairingToken}`,
    },
    body: bundleJson,
  });
  if (res.status === 401 || res.status === 403) {
    throw new Error("pairing.revoked_or_unauthorized");
  }
  if (!res.ok) throw new Error(`pairing.push_http_${res.status}`);
}
