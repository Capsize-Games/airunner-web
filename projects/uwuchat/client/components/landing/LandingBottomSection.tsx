import { useState } from "react";
import { Check, Copy, HeartHandshake, ShieldCheck } from "lucide-react";
import { useTranslation } from "react-i18next";
import {
  DESKTOP_CHECKSUMS_URL,
  DONATE_ETH_ADDRESS,
  DOWNLOAD_PAGE_URL,
  PRO_PAGE_URL,
  SECURITY_PAGE_URL,
} from "../layout/publicShellConstants";
import styles from "./LandingPage.module.css";

export default function LandingBottomSection() {
  const { t } = useTranslation();
  const [copiedEth, setCopiedEth] = useState(false);

  const copyEth = () => {
    navigator.clipboard?.writeText(DONATE_ETH_ADDRESS).catch(() => {});
    setCopiedEth(true);
    setTimeout(() => setCopiedEth(false), 1800);
  };

  return (
    <section id="verify" className={styles.section}>
      <div className={styles.container}>
        <div className={styles.grid2}>
          <div className={styles.card}>
            <div className={styles.cardTopRow}>
              <span className={styles.cardIcon}>
                <ShieldCheck size={18} />
              </span>
              <span className={styles.versionBadge}>Signed &amp; Verified</span>
            </div>
            <h3 className={styles.cardTitle}>{t("landingV2.limits.title")}</h3>
            <p className={styles.cardText}>{t("landingV2.limits.desc")}</p>
            <div className={styles.bottomCardFooter}>
              <div className={styles.verifyRow}>
                <a
                  href={SECURITY_PAGE_URL}
                  className={`${styles.btnSecondary} ${styles.btnCompact}`}
                >
                  <ShieldCheck size={14} /> {t("landingV2.limits.security_btn")}
                </a>
                <a
                  href={DESKTOP_CHECKSUMS_URL}
                  className={`${styles.btnSecondary} ${styles.btnCompact}`}
                >
                  {t("landingV2.install.desktop_checksums")}
                </a>
                <a
                  href={DOWNLOAD_PAGE_URL}
                  className={`${styles.btnSecondary} ${styles.btnCompact}`}
                >
                  {t("landingV2.limits.downloads_btn")}
                </a>
              </div>
            </div>
          </div>

          <div className={styles.card}>
            <div className={styles.cardTopRow}>
              <span className={styles.cardIcon}>
                <HeartHandshake size={18} />
              </span>
              <span className={styles.versionBadge}>Independent &amp; Free</span>
            </div>
            <h3 className={styles.cardTitle}>{t("landingV2.donate.title")}</h3>
            <p className={styles.cardText}>{t("landingV2.donate.desc")}</p>
            <div className={styles.bottomCardFooter}>
              <div className={styles.verifyRow}>
                <a
                  href={PRO_PAGE_URL}
                  className={`${styles.btnSecondary} ${styles.btnCompact}`}
                >
                  <HeartHandshake size={14} /> UwUChat Pro &amp; Tips
                </a>
              </div>
              <div className={styles.codeRow}>
                <span className={styles.donateCode}>
                  ETH: {DONATE_ETH_ADDRESS}
                </span>
                <button
                  type="button"
                  className={styles.copyBtn}
                  onClick={copyEth}
                >
                  {copiedEth ? <Check size={13} /> : <Copy size={13} />}
                  <span>
                    {copiedEth
                      ? t("landingV2.install.copied")
                      : t("landingV2.install.copy")}
                  </span>
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
