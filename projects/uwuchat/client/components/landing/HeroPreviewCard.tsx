import { useState } from "react";
import { Lock, SendHorizontal } from "lucide-react";
import { useTranslation } from "react-i18next";
import { trackUwUChatEvent } from "../layout/publicShellConstants";
import styles from "./LandingPage.module.css";

const DESKTOP_NAV = [
  "Nostr",
  "Fediverse",
  "Bluesky",
  "Matrix",
  "Daily Signal",
  "AI Chat",
] as const;

const SHOWCASE_SCREENS = [
  {
    key: "feeds",
    label: "Feeds",
    src: "/showcase/feeds.webp",
    alt: "UwUChat blended feeds combining Nostr, Fediverse, Bluesky, RSS, Lemmy, and Farcaster",
    caption: "Nostr · Fediverse · Bluesky · Lemmy · Farcaster · RSS",
  },
  {
    key: "ai",
    label: "Local AI",
    src: "/showcase/ai.webp",
    alt: "UwUChat on-device Qwen3 4B AI chat with Markdown and real-time voice",
    caption: "Offline Qwen3 4B · /brief · /compare · Real-time voice",
  },
  {
    key: "digest",
    label: "Daily Signal",
    src: "/showcase/digest.webp",
    alt: "UwUChat Daily Signal cross-network briefing with coverage badges",
    caption: "Cross-network newspaper · Audio briefing queue",
  },
  {
    key: "privacy",
    label: "Privacy",
    src: "/showcase/privacy.webp",
    alt: "UwUChat Privacy Shield, PIN lock, link tracker stripping, and encrypted backups",
    caption: "Screen privacy · Tracker stripping · Encrypted backups",
  },
] as const;

export default function HeroPreviewCard() {
  const { t } = useTranslation();
  const [view, setView] = useState<"android" | "desktop" | "web">("android");
  const [screenKey, setScreenKey] =
    useState<(typeof SHOWCASE_SCREENS)[number]["key"]>("feeds");

  const activeScreen =
    SHOWCASE_SCREENS.find((s) => s.key === screenKey) ?? SHOWCASE_SCREENS[0];

  const statusText =
    view === "android"
      ? t("landingV2.preview.android_status")
      : view === "desktop"
        ? t("landingV2.preview.desktop_status")
        : t("landingV2.preview.status_openrouter");

  const headerTitle =
    view === "android"
      ? t("landingV2.ways.android_title")
      : view === "desktop"
        ? t("landingV2.ways.local_title")
        : t("landingV2.ways.browser_title");

  const selectView = (next: "android" | "desktop" | "web") => {
    setView(next);
    trackUwUChatEvent(`/event/showcase/platform-${next}`);
  };

  const selectScreen = (
    next: (typeof SHOWCASE_SCREENS)[number]["key"],
  ) => {
    setScreenKey(next);
    trackUwUChatEvent(`/event/showcase/${next}`);
  };

  return (
    <div
      className={styles.previewCard}
      aria-label={t("landingV2.preview.aria_label")}
    >
      <div className={styles.previewHead}>
        <div className={styles.previewBot}>
          <div className={styles.previewAvatar} aria-hidden="true">
            <img
              src="/uwuchat-mascot.svg"
              alt=""
              width={26}
              height={26}
              className={styles.previewMascot}
            />
          </div>
          <div className={styles.previewIdentity}>
            <div className={styles.previewName}>{headerTitle}</div>
            <div className={styles.previewStatus}>{statusText}</div>
          </div>
        </div>
        <div className={styles.modeToggle} role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={view === "android"}
            className={`${styles.modeBtn} ${view === "android" ? styles.modeBtnActive : ""}`}
            onClick={() => selectView("android")}
          >
            {t("landingV2.preview.tab_android")}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={view === "desktop"}
            className={`${styles.modeBtn} ${view === "desktop" ? styles.modeBtnActive : ""}`}
            onClick={() => selectView("desktop")}
          >
            {t("landingV2.preview.tab_desktop")}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={view === "web"}
            className={`${styles.modeBtn} ${view === "web" ? styles.modeBtnActive : ""}`}
            onClick={() => selectView("web")}
          >
            {t("landingV2.preview.tab_web")}
          </button>
        </div>
      </div>

      {view === "android" && (
        <div className={styles.showcaseWrap}>
          <div className={styles.showcaseTabs}>
            {SHOWCASE_SCREENS.map((item) => (
              <button
                key={item.key}
                type="button"
                className={`${styles.showcasePill} ${screenKey === item.key ? styles.showcasePillActive : ""}`}
                onClick={() => selectScreen(item.key)}
              >
                {item.label}
              </button>
            ))}
          </div>
          <div className={styles.deviceFrame}>
            <img
              src={activeScreen.src}
              alt={activeScreen.alt}
              className={styles.deviceImg}
              loading="eager"
            />
          </div>
          <div className={styles.showcaseCaption}>{activeScreen.caption}</div>
        </div>
      )}

      {view === "desktop" && (
        <div className={styles.deskMock}>
          <div className={styles.deskSidebar} aria-hidden="true">
            {DESKTOP_NAV.map((item, idx) => (
              <span
                key={item}
                className={`${styles.deskNavItem} ${idx === 0 ? styles.deskNavActive : ""}`}
              >
                {item}
              </span>
            ))}
          </div>
          <div className={styles.deskMain}>
            <div className={styles.bubbleBot}>
              {t("landingV2.preview.desktop_msg_bot")}
            </div>
            <div className={styles.bubbleUser}>
              {t("landingV2.preview.desktop_msg_user")}
            </div>
            <div className={styles.deskComposer} aria-hidden="true">
              <span>{t("landingV2.preview.desktop_composer")}</span>
              <SendHorizontal size={15} />
            </div>
          </div>
        </div>
      )}

      {view === "web" && (
        <div className={styles.previewBody}>
          <div className={styles.bubbleBot}>
            {t("landingV2.preview.msg_bot_1")}
          </div>
          <div className={styles.bubbleUser}>
            {t("landingV2.preview.msg_user_local")}
          </div>
          <div className={styles.bubbleBot}>
            {t("landingV2.preview.msg_bot_local")}
          </div>
        </div>
      )}

      <div className={styles.previewFoot}>
        <span className={styles.inlineLabel}>
          <Lock size={12} />
          {view === "android"
            ? t("landingV2.preview.android_foot")
            : view === "desktop"
              ? t("landingV2.preview.desktop_foot")
              : t("landingV2.preview.foot_local")}
        </span>
        <span>
          {view === "android"
            ? t("landingV2.preview.android_foot_right")
            : view === "desktop"
              ? t("landingV2.preview.desktop_foot_storage")
              : t("landingV2.preview.foot_export")}
        </span>
      </div>
    </div>
  );
}
