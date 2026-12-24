import { useState } from "react";
import { Lock, SendHorizontal, Smartphone } from "lucide-react";
import { useTranslation } from "react-i18next";
import styles from "./LandingPage.module.css";

const DESKTOP_NAV = [
  "Nostr",
  "Fediverse",
  "Bluesky",
  "Matrix",
  "Daily Signal",
  "AI Chat",
] as const;

const ANDROID_CHIPS = [
  "All",
  "Nostr",
  "Fediverse",
  "Bluesky",
  "RSS",
  "Lemmy",
  "Farcaster",
] as const;

export default function HeroPreviewCard() {
  const { t } = useTranslation();
  const [view, setView] = useState<"android" | "desktop" | "web">("android");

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
              width={28}
              height={28}
              className={styles.previewMascot}
            />
          </div>
          <div>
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
            onClick={() => setView("android")}
          >
            {t("landingV2.preview.tab_android")}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={view === "desktop"}
            className={`${styles.modeBtn} ${view === "desktop" ? styles.modeBtnActive : ""}`}
            onClick={() => setView("desktop")}
          >
            {t("landingV2.preview.tab_desktop")}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={view === "web"}
            className={`${styles.modeBtn} ${view === "web" ? styles.modeBtnActive : ""}`}
            onClick={() => setView("web")}
          >
            {t("landingV2.preview.tab_web")}
          </button>
        </div>
      </div>

      {view === "android" && (
        <div className={styles.previewBody}>
          <div className={styles.chipStrip} aria-hidden="true">
            {ANDROID_CHIPS.map((chip, idx) => (
              <span
                key={chip}
                className={`${styles.miniChip} ${idx === 0 ? styles.miniChipActive : ""}`}
              >
                {chip}
              </span>
            ))}
          </div>
          <div className={styles.bubbleBot}>
            {t("landingV2.preview.android_msg_1")}
          </div>
          <div className={styles.bubbleUser}>
            {t("landingV2.preview.android_msg_2")}
          </div>
          <div className={styles.deskComposer} aria-hidden="true">
            <span className={styles.inlineLabel}>
              <Smartphone size={13} />
              {t("landingV2.preview.android_composer")}
            </span>
            <SendHorizontal size={15} />
          </div>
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
