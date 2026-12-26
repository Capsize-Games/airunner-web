import { useTranslation } from "react-i18next";
import { LanguageSwitcher } from "./LanguageSwitcher";
import {
  AIRUNNER_REPO_URL,
  DOWNLOAD_PAGE_URL,
  PRO_PAGE_URL,
  SECURITY_PAGE_URL,
  type PublicGo,
} from "./publicShellConstants";
import styles from "./PublicShell.module.css";

const YEAR = new Date().getFullYear();

const CAPSIZE_MARK_PATH =
  "M 278.25 289.25 L 278.00 339.50 C 236.04 341.66 193.06 341.81 162.00 316.00 L 161.50 316.50 L 178.00 332.50 C 195.49 352.56 218.60 363.42 243.50 367.75 C 263.83 369.49 285.31 368.48 306.25 368.75 L 306.75 317.50 L 278.25 289.25 Z M 239.25 250.00 L 239.00 299.25 L 238.25 300.75 C 218.26 300.48 197.77 301.42 178.25 300.00 C 158.87 296.61 140.74 290.20 125.00 278.00 L 122.50 277.25 L 136.25 291.00 L 145.50 300.00 C 160.92 315.49 179.59 323.10 199.50 327.75 C 221.04 330.93 244.54 329.40 267.25 329.75 L 267.75 278.50 L 239.25 250.00 Z M 278.25 107.75 L 278.00 156.50 C 246.70 158.53 210.50 150.45 190.25 178.00 C 186.68 181.91 184.00 186.19 182.00 190.75 C 178.84 196.60 176.95 202.98 176.00 209.75 L 199.00 210.00 L 200.00 212.75 L 199.75 261.00 C 178.14 261.72 154.77 262.36 133.75 260.00 C 115.27 256.19 98.38 248.54 83.00 237.25 L 96.50 251.25 L 105.25 259.75 C 136.23 293.16 183.29 292.02 228.50 290.00 L 228.50 239.25 L 210.50 221.00 C 212.40 215.72 215.79 210.68 219.75 206.50 C 228.48 195.61 240.62 189.83 253.25 186.75 C 270.47 185.21 288.79 186.35 306.50 186.00 L 306.75 136.00 L 278.25 107.75 Z M 239.25 68.50 L 239.00 117.25 C 232.36 118.97 224.41 117.52 217.25 118.00 L 202.25 118.00 C 195.11 118.12 187.68 117.56 181.50 120.00 C 144.11 127.60 126.48 174.14 140.50 208.00 C 147.62 210.91 156.20 209.38 164.50 209.75 C 164.95 184.84 179.71 160.34 203.25 150.75 C 222.41 143.96 245.93 147.72 267.50 146.75 L 267.75 97.00 L 239.25 68.50 Z M 200.25 29.50 L 199.75 78.25 L 174.50 78.75 L 154.75 79.00 C 146.13 79.03 138.35 81.05 131.25 84.75 C 126.78 86.30 122.98 89.49 119.00 92.25 C 83.89 121.81 91.60 185.06 132.50 204.50 C 131.25 199.60 128.10 194.61 127.75 189.00 C 116.19 149.19 147.36 103.86 190.25 107.75 L 204.50 107.75 L 228.25 107.75 L 228.50 58.00 L 200.25 29.50 Z";

interface PublicFooterProps {
  go: PublicGo;
}

export function PublicFooter({ go }: PublicFooterProps) {
  const { t } = useTranslation();
  return (
    <footer className={styles.footer}>
      <div className={styles.footerInner}>
        <a
          className={styles.capsizeLockup}
          href="https://capsize.online"
          target="_blank"
          rel="noopener noreferrer"
        >
          <svg
            className={styles.capsizeMark}
            viewBox="76 22 238 354"
            fill="none"
            aria-hidden="true"
          >
            <path fill="currentColor" fillRule="evenodd" d={CAPSIZE_MARK_PATH} />
          </svg>
          <span>
            {t("publicNav.copyright", { year: YEAR })} ·{" "}
            {t("publicNav.footer_meta")}
          </span>
        </a>
        <div className={styles.footerLinks}>
          <a href={DOWNLOAD_PAGE_URL}>{t("publicNav.download")}</a>
          <a href={PRO_PAGE_URL}>{t("publicNav.pro", "Pro")}</a>
          <a href={SECURITY_PAGE_URL}>{t("publicNav.security", "Security")}</a>
          <a href="/chat" onClick={go("/chat")}>
            {t("publicNav.web_chat")}
          </a>
          <a href={AIRUNNER_REPO_URL} target="_blank" rel="noreferrer">
            {t("publicNav.ai_runner")}
          </a>
          <a href="/terms" onClick={go("/terms")}>
            {t("publicNav.terms")}
          </a>
          <a href="/privacy" onClick={go("/privacy")}>
            {t("publicNav.privacy")}
          </a>
          <a href="/child-safety">{t("publicNav.child_safety", "Child Safety")}</a>
          <a href="/data-request" onClick={go("/data-request")}>
            {t("publicNav.data_request")}
          </a>
          <span className={styles.mobileLang}>
            <LanguageSwitcher />
          </span>
        </div>
      </div>
    </footer>
  );
}
