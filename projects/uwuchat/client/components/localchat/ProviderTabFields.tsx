import { Check, Copy } from "lucide-react";
import { useTranslation } from "react-i18next";
import { OPENROUTER_PRESET_MODELS } from "../../local_workspace/defaults";
import type { LocalProviderConfig } from "../../local_workspace/types";
import styles from "./LocalChatWorkspace.module.css";

const AIRUNNER_CMD = "airunner-headless --host 127.0.0.1 --port 8080";
const TOKEN_CMD = "cat ~/.local/share/airunner/config/loopback_token";
const OLLAMA_CMD = 'OLLAMA_ORIGINS="https://uwuchat.com" ollama serve';

interface Props {
  draft: LocalProviderConfig;
  setDraft: (next: LocalProviderConfig) => void;
  copiedKey: string;
  onCopy: (id: string, value: string) => void;
}

export default function ProviderTabFields({
  draft,
  setDraft,
  copiedKey,
  onCopy,
}: Props) {
  const { t } = useTranslation();

  if (draft.kind === "openrouter") {
    return (
      <>
        <label className={styles.field}>
          <span>
            {t("localChat.provider.openrouter_key_label")} (
            <a
              href="https://openrouter.ai/keys"
              target="_blank"
              rel="noreferrer"
            >
              {t("localChat.provider.get_key_link")}
            </a>
            )
          </span>
          <input
            type="password"
            className={styles.input}
            autoComplete="off"
            placeholder="sk-or-v1-..."
            value={draft.apiKey}
            onChange={(e) => setDraft({ ...draft, apiKey: e.target.value })}
          />
        </label>
        <label
          className={styles.field}
          style={{ flexDirection: "row", alignItems: "center", gap: 8 }}
        >
          <input
            type="checkbox"
            checked={draft.sessionOnlyKey}
            onChange={(e) =>
              setDraft({ ...draft, sessionOnlyKey: e.target.checked })
            }
          />
          <span>{t("localChat.provider.session_only_label")}</span>
        </label>
        <div className={styles.field}>
          <span>{t("localChat.provider.popular_models")}</span>
          <div className={styles.chips}>
            {OPENROUTER_PRESET_MODELS.map((m) => (
              <button
                key={m.id}
                type="button"
                className={styles.chip}
                onClick={() => setDraft({ ...draft, model: m.id })}
              >
                {m.label}
              </button>
            ))}
          </div>
        </div>
      </>
    );
  }

  if (draft.kind === "airunner") {
    return (
      <>
        <p className={styles.modalDesc} style={{ marginBottom: 10 }}>
          {t("localChat.provider.airunner_desc")}{" "}
          <a
            href="https://github.com/Capsize-Games/airunner"
            target="_blank"
            rel="noreferrer"
          >
            Capsize-Games/airunner
          </a>
        </p>
        <div className={styles.codeBox}>
          <span>{AIRUNNER_CMD}</span>
          <button
            type="button"
            className={styles.ghostBtn}
            onClick={() => onCopy("ar-cmd", AIRUNNER_CMD)}
          >
            {copiedKey === "ar-cmd" ? <Check size={12} /> : <Copy size={12} />}
          </button>
        </div>
        <div className={styles.codeBox}>
          <span>{TOKEN_CMD}</span>
          <button
            type="button"
            className={styles.ghostBtn}
            onClick={() => onCopy("ar-tok", TOKEN_CMD)}
          >
            {copiedKey === "ar-tok" ? <Check size={12} /> : <Copy size={12} />}
          </button>
        </div>
        <label className={styles.field}>
          <span>{t("localChat.provider.airunner_url_label")}</span>
          <input
            className={styles.input}
            value={draft.baseUrl}
            onChange={(e) => setDraft({ ...draft, baseUrl: e.target.value })}
          />
        </label>
        <label className={styles.field}>
          <span>{t("localChat.provider.airunner_token_label")}</span>
          <input
            type="password"
            className={styles.input}
            autoComplete="off"
            placeholder={t("localChat.provider.airunner_token_placeholder")}
            value={draft.apiKey}
            onChange={(e) => setDraft({ ...draft, apiKey: e.target.value })}
          />
        </label>
      </>
    );
  }

  return (
    <>
      <div className={styles.codeBox}>
        <span>{OLLAMA_CMD}</span>
        <button
          type="button"
          className={styles.ghostBtn}
          onClick={() => onCopy("ol-cmd", OLLAMA_CMD)}
        >
          {copiedKey === "ol-cmd" ? <Check size={12} /> : <Copy size={12} />}
        </button>
      </div>
      <label className={styles.field}>
        <span>{t("localChat.provider.ollama_url_label")}</span>
        <input
          className={styles.input}
          value={draft.baseUrl}
          onChange={(e) => setDraft({ ...draft, baseUrl: e.target.value })}
        />
      </label>
    </>
  );
}
