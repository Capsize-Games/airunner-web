import { useEffect, useState } from "react";
import { getAvatarObjectUrl } from "../local_workspace/avatarStore";

/** Resolves a stored avatar Blob id to a cached object URL (or null). */
export function useAvatarUrl(blobId?: string): string | null {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!blobId) {
      setUrl(null);
      return;
    }
    let live = true;
    getAvatarObjectUrl(blobId)
      .then((resolved) => {
        if (live) setUrl(resolved);
      })
      .catch(() => {
        if (live) setUrl(null);
      });
    return () => {
      live = false;
    };
  }, [blobId]);
  return url;
}
