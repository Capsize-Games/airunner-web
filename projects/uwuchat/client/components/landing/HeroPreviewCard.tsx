import { useState } from "react";
import { Lock, SendHorizontal } from "lucide-react";
import { useTranslation } from "react-i18next";
import styles from "./LandingPage.module.css";

const DESKTOP_NAV = [
  "Capsize/Nostr",
  "Mastodon",
  "Bluesky",
  "Reddit",
  "Matrix",
  "Telegram",
  "Rooms",
  "AI Chat",
] as const;

export default function HeroPreviewCard() {
  const { t } = useTranslation();
  const [view, setView] = useState<"desktop" | "web">("desktop");
  const [mode, setMode] = useState<"airunner" | "openrouter">("airunner");
  const isDesktop = view === "desktop";
  const isLocal = mode === "airunner";

  return (
    <div
      className={styles.previewCard}
      aria-label={t("landingV2.preview.aria_label")}
    >
      <div className={styles.previewHead}>
        {isDesktop ? (
          <div className={styles.previewBot}>
            <div>
              <div className={styles.previewName}>
                {t("landingV2.ways.local_title")}
              </div>
              <div className={styles.previewStatus}>
                {t("landingV2.preview.desktop_status")}
              </div>
            </div>
          </div>
        ) : (
          <div className={styles.previewBot}>
            <div className={styles.previewAvatar} aria-hidden="true">
              <svg viewBox="0 0 512 512" width="22" height="22">
                <path
                  d="M110 176v126c0 72 42 118 112 118 39 0 70-16 91-43 19 28 48 43 85 43 45 0 76-26 91-69l-48-17c-9 24-23 36-43 36-28 0-42-20-42-56V176h-57v131c0 43-24 68-62 68-43 0-67-28-67-75V176z"
                  fill="#f6f3ff"
                  transform="translate(-20 -30) scale(.94)"
                />
                <circle cx="198" cy="190" r="19" fill="#38bdf8" />
                <circle cx="314" cy="190" r="19" fill="#38bdf8" />
              </svg>
            </div>
            <div>
              <div className={styles.previewName}>
                {t("landingV2.preview.title")}
              </div>
              <div className={styles.previewStatus}>
                {isLocal
                  ? t("landingV2.preview.status_local")
                  : t("landingV2.preview.status_openrouter")}
              </div>
            </div>
          </div>
        )}
        <div className={styles.modeToggle} role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={isDesktop}
            className={`${styles.modeBtn} ${isDesktop ? styles.modeBtnActive : ""}`}
            onClick={() => setView("desktop")}
          >
            {t("landingV2.preview.tab_desktop")}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={!isDesktop}
            className={`${styles.modeBtn} ${!isDesktop ? styles.modeBtnActive : ""}`}
            onClick={() => setView("web")}
          >
            {t("landingV2.preview.tab_web")}
          </button>
        </div>
      </div>

      {isDesktop ? (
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
      ) : (
        <>
          <div className={styles.previewHead} style={{ justifyContent: "flex-end" }}>
            <div className={styles.modeToggle} role="tablist">
              <button
                type="button"
                role="tab"
                aria-selected={isLocal}
                className={`${styles.modeBtn} ${isLocal ? styles.modeBtnActive : ""}`}
                onClick={() => setMode("airunner")}
              >
                {t("landingV2.preview.tab_local")}
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={!isLocal}
                className={`${styles.modeBtn} ${!isLocal ? styles.modeBtnActive : ""}`}
                onClick={() => setMode("openrouter")}
              >
                {t("landingV2.preview.tab_openrouter")}
              </button>
            </div>
          </div>
          <div className={styles.previewBody}>
            <div className={styles.bubbleBot}>
              {t("landingV2.preview.msg_bot_1")}
            </div>
            <div className={styles.bubbleUser}>
              {isLocal
                ? t("landingV2.preview.msg_user_local")
                : t("landingV2.preview.msg_user_openrouter")}
            </div>
            <div className={styles.bubbleBot}>
              {isLocal
                ? t("landingV2.preview.msg_bot_local")
                : t("landingV2.preview.msg_bot_openrouter")}
            </div>
          </div>
        </>
      )}

      <div className={styles.previewFoot}>
        {isDesktop ? (
          <>
            <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
              <Lock size={12} />
              {t("landingV2.preview.desktop_foot")}
            </span>
            <span>{t("landingV2.preview.desktop_foot_storage")}</span>
          </>
        ) : (
          <>
            <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
              <Lock size={12} />
              {isLocal
                ? t("landingV2.preview.foot_local")
                : t("landingV2.preview.foot_openrouter")}
            </span>
            <span>{t("landingV2.preview.foot_export")}</span>
          </>
        )}
      </div>
    </div>
  );
}
