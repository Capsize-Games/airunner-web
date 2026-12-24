export const GITHUB_URL = "https://github.com/Capsize-Games/uwuchat-oss";
export const AIRUNNER_REPO_URL = "https://github.com/Capsize-Games/airunner";
export const DESKTOP_VERSION = "3.0.0";
export const DESKTOP_LINUX_DEB_URL = `/downloads/UwUChat-${DESKTOP_VERSION}-linux-x86_64.deb`;
export const DESKTOP_LINUX_TAR_URL = `/downloads/UwUChat-${DESKTOP_VERSION}-linux-x86_64.tar.gz`;
export const DESKTOP_WINDOWS_ZIP_URL = `/downloads/UwUChat-${DESKTOP_VERSION}-windows-x64.zip`;
export const DESKTOP_CHECKSUMS_URL = "/downloads/SHA256SUMS.txt";
export const DOWNLOAD_URL = "#install";

// Owner-confirmed donation address (ETH only, 2026-11-01).
export const DONATE_ETH_ADDRESS =
  "0x4897273460cbE91Fc0a843c53AAf7737b5f5Fa29";

export interface PublicNavEvent {
  preventDefault(): void;
}

export type PublicGo = (path: string) => (e: PublicNavEvent) => void;
