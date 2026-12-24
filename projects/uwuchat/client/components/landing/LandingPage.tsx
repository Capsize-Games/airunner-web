import { useEffect } from "react";
import {
  CheckCircle2,
  Download,
  Globe,
  Laptop,
  MessageSquare,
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
} from "../layout/publicShellConstants";
import HeroPreviewCard from "./HeroPreviewCard";
import LandingBottomSection from "./LandingBottomSection";
import styles from "./LandingPage.module.css";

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
    navigate("/chat");
  };

  return (
    <PublicShell stickyFooter={false}>
      <div className={styles.page}>
        <section className={styles.container}>
          <div className={styles.hero}>
            <div>
              <div className={styles.eyebrow}>
                <Sparkles size={13} />
                <span>{t("landingV2.eyebrow")}</span>
              </div>
              <h1 className={styles.title}>{t("landingV2.hero_title")}</h1>
              <p className={styles.lead}>{t("landingV2.hero_lead")}</p>
              <div className={styles.heroActions}>
                <a href={DOWNLOAD_PAGE_URL} className={styles.btnPrimary}>
                  <Smartphone size={16} /> {t("landingV2.cta_android")}
                </a>
                <a href="#install" className={styles.btnSecondary}>
                  <Download size={16} /> {t("landingV2.cta_install")}
                </a>
                <a href="/chat" className={styles.btnSecondary} onClick={goChat}>
                  <MessageSquare size={16} /> {t("landingV2.cta_launch")}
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
        </section>

        <section id="install" className={styles.section}>
          <div className={styles.container}>
            <div className={styles.sectionHeader}>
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
                        <CheckCircle2 size={15} color="#38bdf8" /> {item}
                      </li>
                    ))}
                </ul>
                <div className={styles.cardActions}>
                  <a
                    href={ANDROID_APK_URL}
                    download
                    className={styles.btnPrimary}
                  >
                    <Download size={15} /> {t("landingV2.ways.android_cta")}
                  </a>
                  <a href={DOWNLOAD_PAGE_URL} className={styles.btnSecondary}>
                    {t("landingV2.ways.android_guide")}
                  </a>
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
                        <CheckCircle2 size={15} color="#818cf8" /> {item}
                      </li>
                    ))}
                </ul>
                <div className={styles.cardActions}>
                  <a
                    href={DESKTOP_LINUX_DEB_URL}
                    download
                    className={styles.btnPrimary}
                  >
                    <Download size={15} /> {t("landingV2.install.desktop_download_deb")}
                  </a>
                  <a
                    href={DESKTOP_WINDOWS_ZIP_URL}
                    download
                    className={styles.btnSecondary}
                  >
                    <Download size={15} /> {t("landingV2.install.desktop_download_win")}
                  </a>
                  <a
                    href={DESKTOP_LINUX_TAR_URL}
                    download
                    className={styles.btnSecondary}
                  >
                    {t("landingV2.install.desktop_download_tar")}
                  </a>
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
                        <CheckCircle2 size={15} color="#a78bfa" /> {item}
                      </li>
                    ))}
                </ul>
                <div className={styles.cardActions}>
                  <a href="/chat" className={styles.btnPrimary} onClick={goChat}>
                    <MessageSquare size={15} /> {t("landingV2.ways.web_cta")}
                  </a>
                  <a
                    href={AIRUNNER_REPO_URL}
                    target="_blank"
                    rel="noreferrer"
                    className={styles.btnSecondary}
                  >
                    {t("landingV2.ways.engine_cta")}
                  </a>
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
