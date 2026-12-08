import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { CHARACTER_ACCENTS } from "../../local_workspace/defaults";
import type { LocalProviderConfig } from "../../local_workspace/types";
import { fetchAirunnerVoices } from "../../local_workspace/voice";
import styles from "./LocalChatWorkspace.module.css";

interface Props {
  accent: string;
  onAccent: (value: string) => void;
  temperature: number;
  onTemperature: (value: number) => void;
  voiceId: string;
  onVoiceId: (value: string) => void;
  provider: LocalProviderConfig;
}

function readBrowserVoices(): string[] {
  if (typeof window === "undefined") return [];
  if (typeof window.speechSynthesis?.getVoices !== "function") return [];
  return window.speechSynthesis
    .getVoices()
    .map((v) => v.name || v.voiceURI)
    .filter(Boolean);
}

export default function CharacterStyleFields(props: Props) {
  const { t } = useTranslation();
  const [voices, setVoices] = useState<string[]>(() => readBrowserVoices());
  const { kind, baseUrl, apiKey } = props.provider;

  useEffect(() => {
    let live = true;
    const syncVoices = async () => {
      const browser = readBrowserVoices();
      const airunner =
        kind === "airunner"
          ? await fetchAirunnerVoices(baseUrl, apiKey, "tts").catch(() => [] as string[])
          : [];
      if (!live) return;
      setVoices(Array.from(new Set([...airunner, ...browser])));
    };
    void syncVoices();
    const synth = typeof window !== "undefined" ? window.speechSynthesis : undefined;
    const onChanged = () => {
      void syncVoices();
    };
    synth?.addEventListener?.("voiceschanged", onChanged);
    return () => {
      live = false;
      synth?.removeEventListener?.("voiceschanged", onChanged);
    };
  }, [apiKey, baseUrl, kind]);

  const options =
    props.voiceId && !voices.includes(props.voiceId)
      ? [props.voiceId, ...voices]
      : voices;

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

      <label className={styles.field}>
        <span>{t("localChat.voice.voice_label")}</span>
        <select
          className={styles.input}
          value={props.voiceId}
          onChange={(e) => props.onVoiceId(e.target.value)}
        >
          <option value="">{t("localChat.voice.voice_default")}</option>
          {options.map((id) => (
            <option key={id} value={id}>
              {id}
            </option>
          ))}
        </select>
      </label>
    </>
  );
}
