import { useEffect } from "react";
import {
  CheckCircle2,
  Cpu,
  Download,
  Globe,
  HardDrive,
  KeyRound,
  Laptop,
  MessageSquare,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { useTranslation } from "react-i18next";
import { useLocation, useNavigate } from "react-router-dom";
import { PublicShell } from "../layout/PublicShell";
import HeroPreviewCard from "./HeroPreviewCard";
import InstallTabsSection from "./InstallTabsSection";
import LandingBottomSection from "./LandingBottomSection";
import styles from "./LandingPage.module.css";

const FEATURE_ICONS = [KeyRound, HardDrive, Cpu, ShieldCheck] as const;

export default function LandingPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const location = useLocation();

  useEffect(() => {
    if (location.hash === "#install") {
      document.getElementById("install")?.scrollIntoView({ behavior: "smooth" });
    }
  }, [location.hash]);

  const browserList = t("landingV2.ways.browser_list", {
    returnObjects: true,
  }) as string[];
  const localList = t("landingV2.ways.local_list", {
    returnObjects: true,
  }) as string[];
  const features = t("landingV2.arch.features", {
    returnObjects: true,
  }) as Array<{ title: string; text: string }>;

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
                <a href="#install" className={styles.btnPrimary}>
                  <Download size={16} /> {t("landingV2.cta_install")}
                </a>
                <a
                  href="/chat"
                  className={styles.btnSecondary}
                  onClick={(e) => {
                    e.preventDefault();
                    navigate("/chat");
                  }}
                >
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

        <section className={styles.section}>
          <div className={styles.container}>
            <div className={styles.sectionHeader}>
              <h2 className={styles.sectionTitle}>{t("landingV2.ways.title")}</h2>
              <p className={styles.sectionSub}>{t("landingV2.ways.subtitle")}</p>
            </div>
            <div className={styles.grid2}>
              <div className={`${styles.card} ${styles.cardAccent}`}>
                <span className={styles.cardIcon}>
                  <Laptop size={18} />
                </span>
                <h3 className={styles.cardTitle}>
                  {t("landingV2.ways.local_title")}
                </h3>
                <p className={styles.cardText}>{t("landingV2.ways.local_desc")}</p>
                <ul className={styles.checkList}>
                  {Array.isArray(localList) &&
                    localList.map((item, idx) => (
                      <li key={idx}>
                        <CheckCircle2 size={15} color="#38bdf8" /> {item}
                      </li>
                    ))}
                </ul>
                <div className={styles.cardActions}>
                  <a href="#install" className={styles.btnPrimary}>
                    <Download size={16} /> {t("landingV2.ways.desktop_cta")}
                  </a>
                </div>
              </div>

              <div className={styles.card}>
                <span className={styles.cardIcon}>
                  <Globe size={18} />
                </span>
                <h3 className={styles.cardTitle}>
                  {t("landingV2.ways.browser_title")}
                </h3>
                <p className={styles.cardText}>{t("landingV2.ways.browser_desc")}</p>
                <ul className={styles.checkList}>
                  {Array.isArray(browserList) &&
                    browserList.map((item, idx) => (
                      <li key={idx}>
                        <CheckCircle2 size={15} color="#a78bfa" /> {item}
                      </li>
                    ))}
                </ul>
                <div className={styles.cardActions}>
                  <a
                    href="/chat"
                    className={styles.btnSecondary}
                    onClick={(e) => {
                      e.preventDefault();
                      navigate("/chat");
                    }}
                  >
                    <MessageSquare size={16} /> {t("landingV2.ways.web_cta")}
                  </a>
                </div>
              </div>
            </div>
          </div>
        </section>

        <section className={styles.section}>
          <div className={styles.container}>
            <div className={styles.sectionHeader}>
              <h2 className={styles.sectionTitle}>{t("landingV2.arch.title")}</h2>
              <p className={styles.sectionSub}>{t("landingV2.arch.subtitle")}</p>
            </div>
            <div className={styles.grid2}>
              {Array.isArray(features) &&
                features.map((item, idx) => {
                  const Icon = FEATURE_ICONS[idx % FEATURE_ICONS.length];
                  return (
                    <div key={idx} className={styles.card}>
                      <span className={styles.cardIcon}>
                        <Icon size={18} />
                      </span>
                      <h3 className={styles.cardTitle}>{item.title}</h3>
                      <p className={styles.cardText}>{item.text}</p>
                    </div>
                  );
                })}
            </div>
          </div>
        </section>

        <InstallTabsSection />
        <LandingBottomSection />
      </div>
    </PublicShell>
  );
}
