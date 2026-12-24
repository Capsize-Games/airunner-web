import { useTranslation } from "react-i18next";
import { LanguageSwitcher } from "./LanguageSwitcher";
import {
  AIRUNNER_REPO_URL,
  DOWNLOAD_PAGE_URL,
  SECURITY_PAGE_URL,
  type PublicGo,
} from "./publicShellConstants";
import styles from "./PublicShell.module.css";

const YEAR = new Date().getFullYear();

interface PublicFooterProps {
  go: PublicGo;
}

export function PublicFooter({ go }: PublicFooterProps) {
  const { t } = useTranslation();
  return (
    <footer className={styles.footer}>
      <div className={styles.footerInner}>
        <span>
          {t("publicNav.copyright", { year: YEAR })} ·{" "}
          {t("publicNav.footer_meta")}
        </span>
        <div className={styles.footerLinks}>
          <a href={DOWNLOAD_PAGE_URL}>{t("publicNav.download")}</a>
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
