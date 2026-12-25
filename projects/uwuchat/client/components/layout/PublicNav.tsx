import { MessageSquare } from "lucide-react";
import { useTranslation } from "react-i18next";
import { LanguageSwitcher } from "./LanguageSwitcher";
import {
  DOWNLOAD_PAGE_URL,
  PRO_PAGE_URL,
  SECURITY_PAGE_URL,
  type PublicGo,
} from "./publicShellConstants";
import styles from "./PublicShell.module.css";

interface PublicNavProps {
  go: PublicGo;
}

export function PublicNav({ go }: PublicNavProps) {
  const { t } = useTranslation();

  return (
    <nav className={styles.nav} aria-label="Primary">
      <a href="/" className={styles.brand} onClick={go("/")}>
        <span className={styles.brandMark} aria-hidden="true">
          <img
            src="/uwuchat-mascot.svg"
            alt=""
            width={24}
            height={24}
            className={styles.brandMascot}
          />
        </span>
        <span>UwUChat</span>
      </a>
      <div className={styles.navActions}>
        <span className={styles.langWrap}>
          <LanguageSwitcher />
        </span>
        <a href={DOWNLOAD_PAGE_URL} className={styles.navLink}>
          {t("publicNav.download")}
        </a>
        <a
          href={PRO_PAGE_URL}
          className={`${styles.navLink} ${styles.desktopOnly}`}
        >
          {t("publicNav.pro", "Pro")}
        </a>
        <a
          href={SECURITY_PAGE_URL}
          className={`${styles.navLink} ${styles.desktopOnly}`}
        >
          {t("publicNav.security", "Security")}
        </a>
        <a href="/chat" className={styles.navCta} onClick={go("/chat")}>
          <MessageSquare size={15} />
          <span>{t("publicNav.open_chat")}</span>
        </a>
      </div>
    </nav>
  );
}
