import { useEffect } from "react";
import {
  ArrowRight,
  CheckCircle2,
  Cpu,
  Download,
  Globe,
  Laptop,
  Layers,
  MessageSquare,
  ShieldCheck,
  Smartphone,
  Sparkles,
} from "lucide-react";
import { useTranslation } from "react-i18next";
import { useLocation, useNavigate } from "react-router-dom";
import { PublicShell } from "../layout/PublicShell";
import {
  AIRUNNER_REPO_URL,
  ANDROID_APK_URL,
  DESKTOP_LINUX_DEB_URL,
  DESKTOP_LINUX_TAR_URL,
  DESKTOP_WINDOWS_ZIP_URL,
  DOWNLOAD_PAGE_URL,
  trackUwUChatEvent,
} from "../layout/publicShellConstants";
import HeroPreviewCard from "./HeroPreviewCard";
import LandingBottomSection from "./LandingBottomSection";
import styles from "./LandingPage.module.css";

const OPEN_NETWORKS = [
  "Nostr",
  "Fediverse / Mastodon",
  "Bluesky",
  "Lemmy",
  "Farcaster",
  "RSS",
  "Matrix",
  "On-Device Qwen3 AI",
] as const;

const GALLERY_CARDS = [
  {
    key: "feeds",
    icon: Layers,
    badge: "Open Protocols",
    title: "Break Out of Echo Chambers",
    caption:
      "One calm timeline blending Nostr, Mastodon, Bluesky, Lemmy, Farcaster, and RSS — plus Daily Signal.",
    image: "/showcase/feeds.webp",
    alt: "UwUChat blended open social feeds interface",
  },
  {
    key: "ai",
    icon: Cpu,
    badge: "100% Offline",
    title: "Private On-Device AI & Voice",
    caption:
      "Run Qwen3 4B natively on Android & Desktop with /brief, /compare, article summaries, and live voice.",
    image: "/showcase/ai.webp",
    alt: "UwUChat on-device Qwen3 AI chat interface",
  },
  {
    key: "privacy",
    icon: ShieldCheck,
    badge: "Zero Knowledge",
    title: "Privacy Shield & Encrypted Vault",
    caption:
      "FLAG_SECURE screen privacy, 35+ link trackers stripped, PIN lock, and AES-256-GCM .uwubackup vaults.",
    image: "/showcase/vault.webp",
    alt: "UwUChat Privacy Shield and encrypted vault settings",
  },
] as const;

export default function LandingPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const location = useLocation();

  useEffect(() => {
    if (location.hash === "#install") {
      document.getElementById("install")?.scrollIntoView({ behavior: "smooth" });
    }
  }, [location.hash]);

  const androidList = t("landingV2.ways.android_list", {
    returnObjects: true,
  }) as string[];
  const desktopList = t("landingV2.ways.local_list", {
    returnObjects: true,
  }) as string[];
  const webList = t("landingV2.ways.browser_list", {
    returnObjects: true,
  }) as string[];

  const goChat = (e: { preventDefault(): void }) => {
    e.preventDefault();
    trackUwUChatEvent("/event/cta/web-chat");
    navigate("/chat");
  };

  return (
    <PublicShell stickyFooter={false}>
      <div className={styles.page}>
        <section className={styles.heroBand}>
          <div className={styles.heroGridBg} aria-hidden="true" />
          <div className={styles.container}>
            <div className={styles.hero}>
              <div className={styles.heroCopy}>
                <div className={styles.eyebrow}>
                  <Sparkles size={13} />
                  <span>{t("landingV2.eyebrow")}</span>
                </div>
                <h1 className={styles.title}>{t("landingV2.hero_title")}</h1>
                <p className={styles.lead}>{t("landingV2.hero_lead")}</p>
                <div className={styles.heroActions}>
                  <a
                    href={DOWNLOAD_PAGE_URL}
                    className={styles.btnPrimary}
                    onClick={() => trackUwUChatEvent("/event/cta/download-page")}
                  >
                    <Smartphone size={16} /> {t("landingV2.cta_android")}
                  </a>
                  <a href="/chat" className={styles.btnSecondary} onClick={goChat}>
                    <MessageSquare size={16} /> {t("landingV2.cta_launch")}
                  </a>
                </div>
                <div className={styles.heroSubLink}>
                  <a href="#install" className={styles.textJumpLink}>
                    <Download size={14} />
                    <span>{t("landingV2.cta_install")} — Linux, Windows &amp; SHA-256</span>
                    <ArrowRight size={14} />
                  </a>
                </div>
                <div className={styles.heroMeta}>
                  <span className={styles.heroMetaItem}>
                    <CheckCircle2 size={14} color="#34d399" />{" "}
                    {t("landingV2.meta_zero_bytes")}
                  </span>
                  <span className={styles.heroMetaItem}>
                    <CheckCircle2 size={14} color="#34d399" />{" "}
                    {t("landingV2.meta_providers")}
                  </span>
                  <span className={styles.heroMetaItem}>
                    <CheckCircle2 size={14} color="#34d399" />{" "}
                    {t("landingV2.meta_adult")}
                  </span>
                </div>
              </div>
              <HeroPreviewCard />
            </div>

            <div className={styles.networkRibbon} aria-label="Supported networks">
              <span className={styles.networkRibbonLabel}>Open Stack</span>
              <div className={styles.networkTags}>
                {OPEN_NETWORKS.map((net, idx) => (
                  <span
                    key={net}
                    className={`${styles.networkTag} ${idx === OPEN_NETWORKS.length - 1 ? styles.networkTagAi : ""}`}
                  >
                    {net}
                  </span>
                ))}
              </div>
            </div>
          </div>
        </section>

        <section className={styles.section}>
          <div className={styles.container}>
            <div className={styles.sectionHeader}>
              <span className={styles.sectionKicker}>Inside UwUChat v3.9</span>
              <h2 className={styles.sectionTitle}>Built for signal, not algorithms</h2>
              <p className={styles.sectionSub}>
                Every feed, private message, and AI prompt stays under your control — with zero
                ad trackers and zero cloud lock-in.
              </p>
            </div>
            <div className={styles.galleryGrid}>
              {GALLERY_CARDS.map((card) => {
                const Icon = card.icon;
                return (
                  <article key={card.key} className={styles.galleryCard}>
                    <div className={styles.galleryHead}>
                      <span className={styles.cardIcon}>
                        <Icon size={17} />
                      </span>
                      <span className={styles.versionBadge}>{card.badge}</span>
                    </div>
                    <div className={styles.galleryCopyWrap}>
                      <h3 className={styles.galleryTitle}>{card.title}</h3>
                      <p className={styles.galleryCopy}>{card.caption}</p>
                    </div>
                    <div className={styles.galleryShotWrap}>
                      <img
                        src={card.image}
                        alt={card.alt}
                        className={styles.galleryShot}
                        loading="lazy"
                      />
                    </div>
                  </article>
                );
              })}
            </div>
          </div>
        </section>

        <section id="install" className={styles.section}>
          <div className={styles.container}>
            <div className={styles.sectionHeader}>
              <span className={styles.sectionKicker}>Native &amp; Web</span>
              <h2 className={styles.sectionTitle}>{t("landingV2.ways.title")}</h2>
              <p className={styles.sectionSub}>{t("landingV2.ways.subtitle")}</p>
            </div>

            <div className={styles.grid3}>
              <div className={`${styles.card} ${styles.cardAccent}`}>
                <div className={styles.cardTopRow}>
                  <span className={styles.cardIcon}>
                    <Smartphone size={18} />
                  </span>
                  <span className={styles.versionBadge}>
                    {t("landingV2.ways.android_badge")}
                  </span>
                </div>
                <h3 className={styles.cardTitle}>
                  {t("landingV2.ways.android_title")}
                </h3>
                <p className={styles.cardText}>
                  {t("landingV2.ways.android_desc")}
                </p>
                <ul className={styles.checkList}>
                  {Array.isArray(androidList) &&
                    androidList.map((item, idx) => (
                      <li key={idx}>
                        <CheckCircle2 size={15} color="#38bdf8" />
                        <span>{item}</span>
                      </li>
                    ))}
                </ul>
                <div className={styles.cardFooter}>
                  <a
                    href={ANDROID_APK_URL}
                    download
                    className={`${styles.btnPrimary} ${styles.btnFull}`}
                    onClick={() => trackUwUChatEvent("/event/download/android-apk")}
                  >
                    <Download size={15} /> {t("landingV2.ways.android_cta")}
                  </a>
                  <div className={styles.cardFooterRow}>
                    <a
                      href={DOWNLOAD_PAGE_URL}
                      className={`${styles.btnSecondary} ${styles.btnCompact} ${styles.btnFull}`}
                      onClick={() => trackUwUChatEvent("/event/cta/download-page")}
                    >
                      {t("landingV2.ways.android_guide")}
                    </a>
                  </div>
                </div>
              </div>

              <div className={styles.card}>
                <div className={styles.cardTopRow}>
                  <span className={styles.cardIcon}>
                    <Laptop size={18} />
                  </span>
                  <span className={styles.versionBadge}>
                    {t("landingV2.ways.desktop_badge")}
                  </span>
                </div>
                <h3 className={styles.cardTitle}>
                  {t("landingV2.ways.local_title")}
                </h3>
                <p className={styles.cardText}>{t("landingV2.ways.local_desc")}</p>
                <ul className={styles.checkList}>
                  {Array.isArray(desktopList) &&
                    desktopList.map((item, idx) => (
                      <li key={idx}>
                        <CheckCircle2 size={15} color="#818cf8" />
                        <span>{item}</span>
                      </li>
                    ))}
                </ul>
                <div className={styles.cardFooter}>
                  <a
                    href={DESKTOP_LINUX_DEB_URL}
                    download
                    className={`${styles.btnPrimary} ${styles.btnFull}`}
                    onClick={() => trackUwUChatEvent("/event/download/linux-deb")}
                  >
                    <Download size={15} /> {t("landingV2.install.desktop_download_deb")}
                  </a>
                  <div className={`${styles.cardFooterRow} ${styles.cardFooterSplit}`}>
                    <a
                      href={DESKTOP_WINDOWS_ZIP_URL}
                      download
                      className={`${styles.btnSecondary} ${styles.btnCompact} ${styles.btnFull}`}
                      onClick={() => trackUwUChatEvent("/event/download/windows-zip")}
                    >
                      <Download size={14} /> {t("landingV2.install.desktop_download_win")}
                    </a>
                    <a
                      href={DESKTOP_LINUX_TAR_URL}
                      download
                      className={`${styles.btnSecondary} ${styles.btnCompact} ${styles.btnFull}`}
                      onClick={() => trackUwUChatEvent("/event/download/linux-tar")}
                    >
                      {t("landingV2.install.desktop_download_tar")}
                    </a>
                  </div>
                </div>
              </div>

              <div className={styles.card}>
                <div className={styles.cardTopRow}>
                  <span className={styles.cardIcon}>
                    <Globe size={18} />
                  </span>
                  <span className={styles.versionBadge}>
                    {t("landingV2.ways.web_badge")}
                  </span>
                </div>
                <h3 className={styles.cardTitle}>
                  {t("landingV2.ways.browser_title")}
                </h3>
                <p className={styles.cardText}>
                  {t("landingV2.ways.browser_desc")}
                </p>
                <ul className={styles.checkList}>
                  {Array.isArray(webList) &&
                    webList.map((item, idx) => (
                      <li key={idx}>
                        <CheckCircle2 size={15} color="#a78bfa" />
                        <span>{item}</span>
                      </li>
                    ))}
                </ul>
                <div className={styles.cardFooter}>
                  <a
                    href="/chat"
                    className={`${styles.btnPrimary} ${styles.btnFull}`}
                    onClick={goChat}
                  >
                    <MessageSquare size={15} /> {t("landingV2.ways.web_cta")}
                  </a>
                  <div className={styles.cardFooterRow}>
                    <a
                      href={AIRUNNER_REPO_URL}
                      target="_blank"
                      rel="noreferrer"
                      className={`${styles.btnSecondary} ${styles.btnCompact} ${styles.btnFull}`}
                    >
                      {t("landingV2.ways.engine_cta")}
                    </a>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        <LandingBottomSection />
      </div>
    </PublicShell>
  );
}
