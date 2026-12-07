import { MessageSquare } from "lucide-react";
import { useTranslation } from "react-i18next";
import { useLocation } from "react-router-dom";
import { LanguageSwitcher } from "./LanguageSwitcher";
import {
  AIRUNNER_REPO_URL,
  GITHUB_URL,
  type PublicGo,
  type PublicNavEvent,
} from "./publicShellConstants";
import styles from "./PublicShell.module.css";

interface PublicNavProps {
  go: PublicGo;
}

export function PublicNav({ go }: PublicNavProps) {
  const { t } = useTranslation();
  const location = useLocation();

  const handleInstallClick = (e: PublicNavEvent) => {
    if (location.pathname === "/") {
      e.preventDefault();
      document.getElementById("install")?.scrollIntoView({ behavior: "smooth" });
      return;
    }
    go("/#install")(e);
  };

  return (
    <nav className={styles.nav} aria-label="Primary">
      <a href="/" className={styles.brand} onClick={go("/")}>
        <span className={styles.brandMark} aria-hidden="true">
          <svg viewBox="0 0 512 512" width="20" height="20">
            <path
              d="M110 176v126c0 72 42 118 112 118 39 0 70-16 91-43 19 28 48 43 85 43 45 0 76-26 91-69l-48-17c-9 24-23 36-43 36-28 0-42-20-42-56V176h-57v131c0 43-24 68-62 68-43 0-67-28-67-75V176z"
              fill="#f6f3ff"
              transform="translate(-20 -30) scale(.94)"
            />
            <circle cx="198" cy="190" r="19" fill="#38bdf8" />
            <circle cx="314" cy="190" r="19" fill="#38bdf8" />
          </svg>
        </span>
        <span>UwUChat</span>
      </a>
      <div className={styles.navActions}>
        <span className={styles.langWrap}>
          <LanguageSwitcher />
        </span>
        <a href="/#install" className={styles.navLink} onClick={handleInstallClick}>
          {t("publicNav.download")}
        </a>
        <a
          href={AIRUNNER_REPO_URL}
          className={`${styles.navLink} ${styles.desktopOnly}`}
          target="_blank"
          rel="noreferrer"
        >
          {t("publicNav.ai_runner")}
        </a>
        <a
          href={GITHUB_URL}
          className={`${styles.navLink} ${styles.desktopOnly}`}
          target="_blank"
          rel="noreferrer"
        >
          {t("publicNav.github")}
        </a>
        <a href="/chat" className={styles.navCta} onClick={go("/chat")}>
          <MessageSquare size={15} />
          <span>{t("publicNav.open_chat")}</span>
        </a>
      </div>
    </nav>
  );
}
