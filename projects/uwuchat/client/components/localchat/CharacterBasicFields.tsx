import { useTranslation } from "react-i18next";
import styles from "./LocalChatWorkspace.module.css";

interface Props {
  name: string;
  onName: (value: string) => void;
  tagline: string;
  onTagline: (value: string) => void;
  systemPrompt: string;
  onSystemPrompt: (value: string) => void;
  greeting: string;
  onGreeting: (value: string) => void;
}

export default function CharacterBasicFields(props: Props) {
  const { t } = useTranslation();
  return (
    <>
      <label className={styles.field}>
        <span>{t("localChat.character.name_label")}</span>
        <input
          className={styles.input}
          value={props.name}
          placeholder={t("localChat.character.name_placeholder")}
          onChange={(e) => props.onName(e.target.value)}
        />
      </label>

      <label className={styles.field}>
        <span>{t("localChat.character.tagline_label")}</span>
        <input
          className={styles.input}
          value={props.tagline}
          placeholder={t("localChat.character.tagline_placeholder")}
          onChange={(e) => props.onTagline(e.target.value)}
        />
      </label>

      <label className={styles.field}>
        <span>{t("localChat.character.prompt_label")}</span>
        <textarea
          className={styles.input}
          rows={4}
          value={props.systemPrompt}
          placeholder={t("localChat.character.prompt_placeholder")}
          onChange={(e) => props.onSystemPrompt(e.target.value)}
        />
      </label>

      <label className={styles.field}>
        <span>{t("localChat.character.greeting_label")}</span>
        <textarea
          className={styles.input}
          rows={2}
          value={props.greeting}
          placeholder={t("localChat.character.greeting_placeholder")}
          onChange={(e) => props.onGreeting(e.target.value)}
        />
      </label>
    </>
  );
}
