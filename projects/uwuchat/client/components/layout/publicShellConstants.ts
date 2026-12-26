declare global {
  interface Window {
    capsizeCount?: (path: string) => void;
  }
}

export const GITHUB_URL = "https://github.com/Capsize-Games/uwuchat-oss";
export const AIRUNNER_REPO_URL = "https://github.com/Capsize-Games/airunner";
export const ANDROID_VERSION = "4.1.7";
export const ANDROID_APK_URL = `/downloads/UwUChat-${ANDROID_VERSION}-android-arm64.apk`;
export const DESKTOP_VERSION = "4.1.0";
export const WINDOWS_VERSION = "3.0.0";
export const DESKTOP_LINUX_DEB_URL = `/downloads/UwUChat-${DESKTOP_VERSION}-linux-x86_64.deb`;
export const DESKTOP_LINUX_TAR_URL = `/downloads/UwUChat-${DESKTOP_VERSION}-linux-x86_64.tar.gz`;
export const DESKTOP_WINDOWS_ZIP_URL = `/downloads/UwUChat-${WINDOWS_VERSION}-windows-x64.zip`;
export const DESKTOP_CHECKSUMS_URL = "/downloads/SHA256SUMS.txt";
export const DOWNLOAD_PAGE_URL = "/download";
export const PRO_PAGE_URL = "/pro";
export const SECURITY_PAGE_URL = "/security";
export const DOWNLOAD_URL = "#install";

// Owner-confirmed donation address (ETH only, 2026-11-01).
export const DONATE_ETH_ADDRESS =
  "0x4897273460cbE91Fc0a843c53AAf7737b5f5Fa29";

export interface PublicNavEvent {
  preventDefault(): void;
}

export type PublicGo = (path: string) => (e: PublicNavEvent) => void;

/** Send a first-party, cookie-free adoption/download event to stats.capsize.online. */
export function trackUwUChatEvent(eventPath: string): void {
  try {
    if (typeof window !== "undefined" && typeof window.capsizeCount === "function") {
      window.capsizeCount(eventPath);
    }
  } catch {
    // Never disrupt navigation or downloads if analytics is blocked.
  }
}
