import { useCallback, useEffect, useState } from "react";
import {
  isUnlockRequired,
  reconnectWs,
} from "@/features/api/WsApiClient";
import { unlockCapsizeLogin } from "../api/capsize";
import { useAuth } from "./useAuth";
import { useLocalNode } from "./useLocalNode";

type SecretKind = "password" | "unlock-secret";

const STATUS_URL = "/api/v1/auth/capsize/client-keys/status";

/** Resolve which secret unlocks this account on this backend. */
async function resolveSecretKind(
  local: boolean,
  token: string,
): Promise<SecretKind> {
  if (!local) return "password";
  try {
    const res = await fetch(STATUS_URL, {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    });
    if (!res.ok) return "password";
    const body = (await res.json()) as { migrated?: boolean };
    return body.migrated === true ? "unlock-secret" : "password";
  } catch {
    return "password";
  }
}

export function useEncryptionLocked() {
  const auth = useAuth();
  const localNode = useLocalNode();
  const [locked, setLocked] = useState(isUnlockRequired());
  const [kind, setKind] = useState<SecretKind>("password");
  const [secret, setSecret] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!auth.isAuthenticated) return;
    let cancelled = false;
    const onLock = async () => {
      const token = auth.accessToken;
      if (!token) return;
      const resolved = await resolveSecretKind(
        localNode === true,
        token,
      );
      if (!cancelled) {
        setKind(resolved);
        setSecret("");
        setError("");
        setLocked(true);
      }
    };
    if (isUnlockRequired()) void onLock();
    window.addEventListener(
      "airunner:encryption-unlock-required",
      onLock,
    );
    return () => {
      cancelled = true;
      window.removeEventListener(
        "airunner:encryption-unlock-required",
        onLock,
      );
    };
  }, [auth.isAuthenticated, auth.accessToken, localNode]);

  const unlock = useCallback(async () => {
    const token = auth.accessToken;
    if (!token || !secret || busy) return;
    setBusy(true);
    setError("");
    try {
      const pair = await unlockCapsizeLogin(token, secret);
      await auth.acceptTokens(pair.access_token, pair.refresh_token);
      setLocked(false);
      setSecret("");
      reconnectWs();
    } catch {
      setError("unlock-failed");
    } finally {
      setBusy(false);
    }
  }, [auth, secret, busy]);

  return { locked, kind, secret, setSecret, busy, error, unlock };
}
