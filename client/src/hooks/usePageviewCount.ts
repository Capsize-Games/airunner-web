import { useEffect } from "react";
import { useLocation } from "react-router-dom";

declare global {
  interface Window {
    capsizeCount?: (path: string) => void;
  }
}

function countPath(path: string): void {
  if (window.capsizeCount) {
    window.capsizeCount(path);
    return;
  }
  const onLoad = (): void => {
    window.capsizeCount?.(path);
  };
  window.addEventListener("load", onLoad, { once: true });
}

/** Counts a pageview on every client-side route change. */
export function usePageviewCount(): void {
  const { pathname } = useLocation();
  useEffect(() => {
    countPath(pathname);
  }, [pathname]);
}
