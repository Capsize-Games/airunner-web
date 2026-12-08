import { useTranslation } from "react-i18next";
import styles from "./LocalChatWorkspace.module.css";

interface Props {
  previewUrl: string | null;
  fallbackName: string;
  fallbackAccent: string;
  hasAvatar: boolean;
  error: string | null;
  onFile: (file: File) => void;
  onRemove: () => void;
}

export default function CharacterAvatarField(props: Props) {
  const { t } = useTranslation();
  return (
    <div className={styles.field}>
      <span>{t("localChat.character.avatar_label")}</span>
      <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
        {props.previewUrl ? (
          <img
            src={props.previewUrl}
            alt=""
            className={styles.avatar}
            style={{ objectFit: "cover", width: 44, height: 44 }}
          />
        ) : (
          <span
            className={styles.avatar}
            style={{ background: props.fallbackAccent }}
            aria-hidden="true"
          >
            {(props.fallbackName || "?").slice(0, 1).toUpperCase()}
          </span>
        )}
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <label className={styles.ghostBtn} style={{ cursor: "pointer" }}>
            {t("localChat.character.avatar_choose")}
            <input
              type="file"
              accept="image/jpeg,image/png,image/webp"
              style={{ display: "none" }}
              onChange={(e) => {
                const file = e.target.files?.[0];
                e.target.value = "";
                if (file) props.onFile(file);
              }}
            />
          </label>
          {props.hasAvatar && (
            <button
              type="button"
              className={`${styles.ghostBtn} ${styles.dangerBtn}`}
              onClick={props.onRemove}
            >
              {t("localChat.character.avatar_remove")}
            </button>
          )}
        </div>
      </div>
      <small style={{ opacity: 0.75 }}>
        {t("localChat.character.avatar_hint")}
      </small>
      {props.error && (
        <small role="alert" style={{ color: "#fca5a5" }}>
          {props.error}
        </small>
      )}
    </div>
  );
}
