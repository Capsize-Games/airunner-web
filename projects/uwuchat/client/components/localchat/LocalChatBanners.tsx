import { useTranslation } from "react-i18next";
import styles from "./LocalChatWorkspace.module.css";

interface Props {
  providerReady: boolean;
  crisisVisible: boolean;
  statusNote: string;
  storageError: string | null;
  onRetrySave: () => void;
  onOpenProvider: () => void;
  onDismissCrisis: () => void;
  onClearStatus: () => void;
}

export default function LocalChatBanners({
  providerReady,
  crisisVisible,
  statusNote,
  storageError,
  onRetrySave,
  onOpenProvider,
  onDismissCrisis,
  onClearStatus,
}: Props) {
  const { t } = useTranslation();

  return (
    <>
      {storageError && (
        <div
          className={`${styles.banner} ${styles.crisisBanner}`}
          role="alert"
        >
          <span>
            <strong>{t("localChat.storage.banner_title")}</strong>{" "}
            {t("localChat.storage.banner_body")}
          </span>
          <button
            type="button"
            className={styles.ghostBtn}
            onClick={onRetrySave}
          >
            {t("localChat.storage.retry")}
          </button>
        </div>
      )}
      {!providerReady && (
        <div className={`${styles.banner} ${styles.setupBanner}`}>
          <span>{t("localChat.banners.connect_prefix")}</span>
          <button
            type="button"
            className={styles.sendBtn}
            onClick={onOpenProvider}
          >
            {t("localChat.banners.connect_btn")}
          </button>
        </div>
      )}

      {crisisVisible && (
        <div className={`${styles.banner} ${styles.crisisBanner}`} role="status">
          <span>
            <strong>{t("localChat.banners.crisis_strong")}</strong>{" "}
            {t("localChat.banners.crisis_body")}{" "}
            <a
              href="https://www.iasp.info/resources/Crisis_Centres/"
              target="_blank"
              rel="noreferrer"
              style={{ color: "#fde68a" }}
            >
              {t("localChat.banners.crisis_link")}
            </a>
            . {t("localChat.banners.crisis_note")}
          </span>
          <button
            type="button"
            className={styles.ghostBtn}
            onClick={onDismissCrisis}
          >
            {t("localChat.banners.dismiss_btn")}
          </button>
        </div>
      )}

      {statusNote && (
        <div className={`${styles.banner} ${styles.setupBanner}`}>
          <span>{statusNote}</span>
          <button
            type="button"
            className={styles.ghostBtn}
            onClick={onClearStatus}
          >
            {t("localChat.banners.close_btn")}
          </button>
        </div>
      )}
    </>
  );
}
