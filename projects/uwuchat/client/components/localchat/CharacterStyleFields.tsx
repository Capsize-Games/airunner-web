import { useTranslation } from "react-i18next";
import { CHARACTER_ACCENTS } from "../../local_workspace/defaults";
import styles from "./LocalChatWorkspace.module.css";

interface Props {
  accent: string;
  onAccent: (value: string) => void;
  temperature: number;
  onTemperature: (value: number) => void;
}

export default function CharacterStyleFields(props: Props) {
  const { t } = useTranslation();
  return (
    <>
      <div className={styles.field}>
        <span>{t("localChat.character.accent_label")}</span>
        <div className={styles.chips}>
          {CHARACTER_ACCENTS.map((hex) => (
            <button
              key={hex}
              type="button"
              aria-label={`Color ${hex}`}
              onClick={() => props.onAccent(hex)}
              style={{
                width: 26,
                height: 26,
                borderRadius: 999,
                background: hex,
                border:
                  props.accent === hex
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
            value: props.temperature.toFixed(2),
          })}
        </span>
        <input
          type="range"
          min={0.1}
          max={1.4}
          step={0.05}
          value={props.temperature}
          onChange={(e) => props.onTemperature(parseFloat(e.target.value))}
        />
      </label>
    </>
  );
}
