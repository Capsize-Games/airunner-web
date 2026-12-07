import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { CHARACTER_ACCENTS } from "../../local_workspace/defaults";
import type { LocalCharacter } from "../../local_workspace/types";
import styles from "./LocalChatWorkspace.module.css";

interface Props {
  editing: LocalCharacter | null;
  onClose: () => void;
  onSave: (data: Omit<LocalCharacter, "id" | "createdAt">) => void;
  onDelete?: (id: string) => void;
}

export default function CharacterModal({
  editing,
  onClose,
  onSave,
  onDelete,
}: Props) {
  const { t } = useTranslation();
  const [name, setName] = useState(editing?.name ?? "");
  const [tagline, setTagline] = useState(editing?.tagline ?? "");
  const [systemPrompt, setSystemPrompt] = useState(
    editing?.systemPrompt ?? "",
  );
  const [greeting, setGreeting] = useState(editing?.greeting ?? "");
  const [accent, setAccent] = useState(
    editing?.accent ?? CHARACTER_ACCENTS[0],
  );
  const [temperature, setTemperature] = useState(editing?.temperature ?? 0.8);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const handleSubmit = () => {
    const cleanName = name.trim();
    if (!cleanName) return;
    onSave({
      name: cleanName,
      tagline: tagline.trim() || t("localChat.character.default_tagline"),
      systemPrompt:
        systemPrompt.trim() ||
        t("localChat.character.default_prompt", { name: cleanName }),
      greeting:
        greeting.trim() ||
        t("localChat.character.default_greeting", { name: cleanName }),
      accent,
      temperature,
    });
    onClose();
  };

  return (
    <div className={styles.modalBackdrop} role="dialog" aria-modal="true">
      <div className={styles.modalCard}>
        <h2 className={styles.modalTitle}>
          {editing
            ? t("localChat.character.edit_title", { name: editing.name })
            : t("localChat.character.create_title")}
        </h2>
        <p className={styles.modalDesc}>{t("localChat.character.desc")}</p>

        <label className={styles.field}>
          <span>{t("localChat.character.name_label")}</span>
          <input
            className={styles.input}
            value={name}
            placeholder={t("localChat.character.name_placeholder")}
            onChange={(e) => setName(e.target.value)}
          />
        </label>

        <label className={styles.field}>
          <span>{t("localChat.character.tagline_label")}</span>
          <input
            className={styles.input}
            value={tagline}
            placeholder={t("localChat.character.tagline_placeholder")}
            onChange={(e) => setTagline(e.target.value)}
          />
        </label>

        <label className={styles.field}>
          <span>{t("localChat.character.prompt_label")}</span>
          <textarea
            className={styles.input}
            rows={4}
            value={systemPrompt}
            placeholder={t("localChat.character.prompt_placeholder")}
            onChange={(e) => setSystemPrompt(e.target.value)}
          />
        </label>

        <label className={styles.field}>
          <span>{t("localChat.character.greeting_label")}</span>
          <textarea
            className={styles.input}
            rows={2}
            value={greeting}
            placeholder={t("localChat.character.greeting_placeholder")}
            onChange={(e) => setGreeting(e.target.value)}
          />
        </label>

        <div className={styles.field}>
          <span>{t("localChat.character.accent_label")}</span>
          <div className={styles.chips}>
            {CHARACTER_ACCENTS.map((hex) => (
              <button
                key={hex}
                type="button"
                aria-label={`Color ${hex}`}
                onClick={() => setAccent(hex)}
                style={{
                  width: 26,
                  height: 26,
                  borderRadius: 999,
                  background: hex,
                  border:
                    accent === hex
                      ? "2px solid #fff"
                      : "2px solid transparent",
                  cursor: "pointer",
                }}
              />
            ))}
          </div>
        </div>

        <label className={styles.field}>
          <span>
            {t("localChat.character.temperature_label", {
              value: temperature.toFixed(2),
            })}
          </span>
          <input
            type="range"
            min={0.1}
            max={1.4}
            step={0.05}
            value={temperature}
            onChange={(e) => setTemperature(parseFloat(e.target.value))}
          />
        </label>

        <div className={styles.modalFooter}>
          {editing && onDelete && (
            <button
              type="button"
              className={`${styles.ghostBtn} ${styles.dangerBtn}`}
              style={{ marginRight: "auto" }}
              onClick={() => {
                onDelete(editing.id);
                onClose();
              }}
            >
              {t("localChat.character.delete_btn")}
            </button>
          )}
          <button type="button" className={styles.ghostBtn} onClick={onClose}>
            {t("localChat.character.cancel_btn")}
          </button>
          <button
            type="button"
            className={styles.sendBtn}
            disabled={!name.trim()}
            onClick={handleSubmit}
          >
            {t("localChat.character.save_btn")}
          </button>
        </div>
      </div>
    </div>
  );
}
