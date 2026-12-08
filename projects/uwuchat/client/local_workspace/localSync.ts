/**
 * Multi-tab safety for `/chat` browser-local storage.
 *
 * Notifies sibling tabs over `BroadcastChannel` (with a `localStorage`
 * `storage`-event fallback for older Safari) on wipe/write so a background
 * tab cannot overwrite or resurrect wiped data.
 */

export type LocalSignal = "uwuchat-wipe" | "uwuchat-write";

const CHANNEL_NAME = "uwuchat-local";
const FALLBACK_KEY = "uwuchat_local_v1_signal";
const TAB_ID = `tab-${Date.now().toString(36)}-${Math.floor(Math.random() * 2 ** 31).toString(36)}`;

function openChannel(): BroadcastChannel | null {
  try {
    if (typeof BroadcastChannel !== "undefined") {
      return new BroadcastChannel(CHANNEL_NAME);
    }
  } catch {
    // Older Safari: fall through to the storage-event fallback.
  }
  return null;
}

export function notifyLocalTabs(signal: LocalSignal): void {
  const channel = openChannel();
  if (channel) {
    try {
      channel.postMessage({ signal, from: TAB_ID });
      channel.close();
      return;
    } catch {
      // Fall through to the fallback below.
    }
  }
  try {
    window.localStorage.setItem(
      FALLBACK_KEY,
      JSON.stringify({ signal, from: TAB_ID, at: Date.now() }),
    );
  } catch {
    // Storage unavailable; nothing to notify through.
  }
}

export function onLocalSignal(callback: (signal: LocalSignal) => void) {
  const channel = openChannel();
  const isSignal = (value: unknown): value is LocalSignal =>
    value === "uwuchat-wipe" || value === "uwuchat-write";
  const accept = (data: unknown) => {
    if (isSignal(data)) {
      callback(data);
      return;
    }
    if (data && typeof data === "object") {
      const { signal, from } = data as { signal?: unknown; from?: unknown };
      if (from !== TAB_ID && isSignal(signal)) callback(signal);
    }
  };
  let onStorage: ((event: StorageEvent) => void) | null = null;
  if (channel) {
    channel.onmessage = (event: MessageEvent) => accept(event.data);
  } else {
    onStorage = (event: StorageEvent) => {
      if (event.key !== FALLBACK_KEY || !event.newValue) return;
      try {
        accept(JSON.parse(event.newValue) as unknown);
      } catch {
        // Ignore malformed fallback payloads.
      }
    };
    window.addEventListener("storage", onStorage);
  }
  return () => {
    try {
      channel?.close();
    } catch {
      // Ignore close failures during teardown.
    }
    if (onStorage) window.removeEventListener("storage", onStorage);
  };
}
