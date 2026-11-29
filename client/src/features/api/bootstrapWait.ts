/**
 * Bootstrap wait with timeout.
 *
 * The server skips the bootstrap push when the session is stale
 * (DEK cache miss) and sends force_logout instead. Without a
 * timeout, waitForBootstrap() hangs forever and roster components
 * never fall back to individual RPC calls.
 */
import { waitForBootstrap } from "./WsApiClient";

export async function waitForBootstrapWithTimeout(
  timeoutMs = 5000,
): Promise<Record<string, unknown>> {
  let timer: ReturnType<typeof setTimeout> | null = null;
  try {
    const timeout = new Promise<Record<string, unknown>>(
      (_, reject) => {
        timer = setTimeout(() => {
          reject(new Error("bootstrap timeout"));
        }, timeoutMs);
      },
    );
    return await Promise.race([waitForBootstrap(), timeout]);
  } finally {
    if (timer) clearTimeout(timer);
  }
}
