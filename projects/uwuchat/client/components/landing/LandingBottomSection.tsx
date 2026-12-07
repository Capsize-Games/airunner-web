import { useState } from "react";
import { Check, CheckCircle2, Copy, HeartHandshake } from "lucide-react";
import { useTranslation } from "react-i18next";
import {
  DONATE_ETH_ADDRESS,
  DOWNLOAD_URL,
  GITHUB_URL,
} from "../layout/publicShellConstants";
import styles from "./LandingPage.module.css";

export default function LandingBottomSection() {
  const { t } = useTranslation();
  const [copiedEth, setCopiedEth] = useState(false);

  const limits = t("landingV2.limits.items", {
    returnObjects: true,
  }) as string[];

  const copyEth = () => {
    navigator.clipboard?.writeText(DONATE_ETH_ADDRESS).catch(() => {});
    setCopiedEth(true);
    setTimeout(() => setCopiedEth(false), 1800);
  };

  return (
    <section id="get-it" className={styles.section}>
      <div className={styles.container}>
        <div className={styles.grid2}>
          <div className={styles.card}>
            <span className={styles.cardIcon}>
              <HeartHandshake size={18} />
            </span>
            <h3 className={styles.cardTitle}>{t("landingV2.donate.title")}</h3>
            <p className={styles.cardText}>{t("landingV2.donate.desc")}</p>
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
            <div className={styles.heroActions} style={{ marginBottom: 0 }}>
              <a
                href={GITHUB_URL}
                target="_blank"
                rel="noreferrer"
                className={styles.btnSecondary}
              >
                {t("landingV2.donate.source_btn")}
              </a>
              <a href={DOWNLOAD_URL} className={styles.btnSecondary}>
                {t("landingV2.donate.linux_btn")}
              </a>
            </div>
          </div>

          <div className={styles.card}>
            <h3 className={styles.cardTitle}>{t("landingV2.limits.title")}</h3>
            <ul className={styles.checkList}>
              {Array.isArray(limits) &&
                limits.map((line, idx) => (
                  <li key={idx}>
                    <CheckCircle2 size={15} color="#94a3b8" /> {line}
                  </li>
                ))}
            </ul>
          </div>
        </div>
      </div>
    </section>
  );
}
