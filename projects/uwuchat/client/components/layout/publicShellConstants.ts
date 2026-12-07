export const GITHUB_URL = "https://github.com/Capsize-Games/uwuchat-oss";
export const AIRUNNER_REPO_URL = "https://github.com/Capsize-Games/airunner";
export const DOWNLOAD_URL =
  "https://github.com/Capsize-Games/uwuchat-oss/releases/download/" +
  "local-node-v0.1.0/UwUChat-LocalNode-0.1.0-x86_64.AppImage";

// Owner-confirmed donation address (ETH only, 2026-11-01).
export const DONATE_ETH_ADDRESS =
  "0x4897273460cbE91Fc0a843c53AAf7737b5f5Fa29";

export interface PublicNavEvent {
  preventDefault(): void;
}

export type PublicGo = (path: string) => (e: PublicNavEvent) => void;
