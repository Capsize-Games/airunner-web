import { useState } from "react";
import { useTranslation } from "react-i18next";
import {
  UWU_TEMPLATES,
  buildPresetPrompt,
  describeTemplate,
  generateCardDraft,
  type UwuTemplate,
} from "../../local_workspace/characterPresets";
import type { LocalProviderConfig } from "../../local_workspace/types";
import styles from "./LocalChatWorkspace.module.css";

interface Preset {
  systemPrompt: string;
  tagline: string;
}

interface Props {
  selected: number;
  name: string;
  config: LocalProviderConfig;
  providerReady: boolean;
  onPick: (index: number, preset: Preset | null) => void;
  onGenerated: (draft: { systemPrompt: string; greeting: string }) => void;
}

export default function CharacterTemplatePicker(props: Props) {
  const { t } = useTranslation();
  const [generating, setGenerating] = useState(false);
  const [generateError, setGenerateError] = useState(false);

  const handleGenerate = async () => {
    if (props.selected < 0 || generating) return;
    const template: UwuTemplate = UWU_TEMPLATES[props.selected];
    setGenerating(true);
    setGenerateError(false);
    const draft = await generateCardDraft({
      config: props.config,
      template,
      name: props.name,
      providerReady: props.providerReady,
    });
    setGenerating(false);
    if (!draft) {
      setGenerateError(true);
      return;
    }
    props.onGenerated(draft);
  };

  return (
    <div className={styles.field}>
      <span>{t("localChat.character.template_label")}</span>
      <select
        className={styles.input}
        value={props.selected}
        onChange={(e) => {
          const idx = Number(e.target.value);
          props.onPick(idx, idx >= 0 ? buildPresetPrompt(UWU_TEMPLATES[idx]) : null);
        }}
        aria-label={t("localChat.character.template_label")}
      >
        <option value={-1}>{t("localChat.character.template_none")}</option>
        {UWU_TEMPLATES.map((template, idx) => (
          <option key={idx} value={idx}>
            {describeTemplate(template)}
          </option>
        ))}
      </select>
      <small style={{ opacity: 0.75 }}>
        {t("localChat.character.template_hint")}
      </small>
      <div>
        <button
          type="button"
          className={styles.ghostBtn}
          disabled={
            !props.providerReady || props.selected < 0 || generating
          }
          onClick={() => void handleGenerate()}
          title={t("localChat.character.generate_hint")}
        >
          {generating
            ? t("localChat.character.generating_bio")
            : t("localChat.character.generate_bio_btn")}
        </button>
      </div>
      {generateError && (
        <small role="alert" style={{ color: "#fca5a5" }}>
          {t("localChat.character.generate_failed")}
        </small>
      )}
    </div>
  );
}
