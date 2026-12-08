import { useTranslation } from "react-i18next";
import type {
  LocalProviderConfig,
  ModelCapabilities,
} from "../../local_workspace/types";
import styles from "./LocalChatWorkspace.module.css";

interface Props {
  draft: LocalProviderConfig;
  setDraft: (next: LocalProviderConfig) => void;
  probed: ModelCapabilities[] | undefined;
}

function capabilityLine(cap: ModelCapabilities): string {
  const bits: string[] = [];
  if (cap.contextLength) bits.push(`~${cap.contextLength} ctx`);
  if (cap.supportsVision) bits.push("vision");
  if (cap.supportsTools) bits.push("tools");
  return bits.length > 0 ? bits.join(" · ") : "—";
}

export default function ProviderMemoryFields({ draft, setDraft, probed }: Props) {
  const { t } = useTranslation();
  const cached = draft.capabilitiesCache ?? [];
  const shown = probed && probed.length > 0 ? probed : cached;

  return (
    <>
      <div className={styles.field}>
        <span>{t("localChat.provider.memory_title")}</span>
        <small style={{ opacity: 0.75 }}>
          {t("localChat.provider.memory_desc")}
        </small>
      </div>

      <label
        className={styles.field}
        style={{ flexDirection: "row", alignItems: "center", gap: 8 }}
      >
        <input
          type="checkbox"
          checked={Boolean(draft.autoSummarize)}
          onChange={(e) => setDraft({ ...draft, autoSummarize: e.target.checked })}
        />
        <span>{t("localChat.provider.auto_summarize_label")}</span>
      </label>
      <small style={{ opacity: 0.75 }}>
        {t("localChat.provider.auto_summarize_hint")}
      </small>

      {draft.autoSummarize && (
        <label className={styles.field}>
          <span>{t("localChat.provider.summarizer_model_label")}</span>
          <input
            className={styles.input}
            value={draft.summarizerModel ?? ""}
            placeholder={t("localChat.provider.summarizer_model_hint")}
            onChange={(e) => setDraft({ ...draft, summarizerModel: e.target.value })}
          />
        </label>
      )}

      <label className={styles.field}>
        <span>{t("localChat.provider.context_override_label")}</span>
        <input
          className={styles.input}
          type="number"
          min={0}
          step={1024}
          value={draft.contextLengthOverride || ""}
          placeholder={t("localChat.provider.context_override_hint")}
          onChange={(e) => {
            const num = Number(e.target.value);
            setDraft({
              ...draft,
              contextLengthOverride: Number.isFinite(num) && num > 0 ? Math.floor(num) : 0,
            });
          }}
        />
      </label>

      <label className={styles.field}>
        <span>{t("localChat.provider.embeddings_label")}</span>
        <select
          className={styles.input}
          value={draft.embeddingsMode ?? "none"}
          onChange={(e) =>
            setDraft({
              ...draft,
              embeddingsMode: e.target.value as LocalProviderConfig["embeddingsMode"],
            })
          }
        >
          <option value="none">{t("localChat.provider.embeddings_none")}</option>
          <option value="local">{t("localChat.provider.embeddings_local")}</option>
          <option value="cloud">{t("localChat.provider.embeddings_cloud")}</option>
        </select>
        {draft.embeddingsMode === "cloud" && (
          <small style={{ opacity: 0.75 }}>
            {t("localChat.provider.embeddings_cloud_note")}
          </small>
        )}
      </label>

      <label className={styles.field}>
        <span>{t("localChat.voice.endpoint_label")}</span>
        <input
          className={styles.input}
          value={draft.voiceEndpoint ?? ""}
          placeholder={t("localChat.voice.endpoint_placeholder")}
          onChange={(e) => setDraft({ ...draft, voiceEndpoint: e.target.value })}
        />
      </label>

      <label className={styles.field}>
        <span>{t("localChat.provider.search_endpoint_label")}</span>
        <input
          className={styles.input}
          value={draft.searchEndpoint ?? ""}
          placeholder={t("localChat.provider.search_endpoint_placeholder")}
          onChange={(e) => setDraft({ ...draft, searchEndpoint: e.target.value })}
        />
        <span className={styles.modalDesc}>
          {t("localChat.provider.search_endpoint_desc")}
        </span>
      </label>

      <div className={styles.field}>
        <span>{t("localChat.provider.capabilities_title")}</span>
        {shown.length === 0 ? (
          <small style={{ opacity: 0.75 }}>
            {t("localChat.provider.capabilities_empty")}
          </small>
        ) : (
          <div className={styles.chips}>
            {shown.slice(0, 8).map((cap) => (
              <span key={cap.id} className={styles.chip} title={cap.id}>
                {cap.id}: {capabilityLine(cap)}
              </span>
            ))}
          </div>
        )}
      </div>
    </>
  );
}
