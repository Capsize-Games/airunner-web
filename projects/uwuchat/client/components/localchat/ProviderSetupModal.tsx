import { useEffect, useState } from "react";
import { Cpu, Globe, Terminal } from "lucide-react";
import { useTranslation } from "react-i18next";
import { DEFAULT_ENDPOINTS, DEFAULT_MODELS } from "../../local_workspace/defaults";
import { probeDirectProvider } from "../../local_workspace/directChatClient";
import { validateSearchEndpoint } from "../../local_workspace/fetchGuard";
import type {
  DirectProbeResult,
  LocalProviderConfig,
  LocalProviderKind,
} from "../../local_workspace/types";
import { validateCustomVoiceEndpoint } from "../../local_workspace/urlValidation";
import {
  loadSearchEndpoint,
  saveSearchEndpoint,
} from "../../local_workspace/workspaceStore";
import styles from "./LocalChatWorkspace.module.css";
import ProviderMemoryFields from "./ProviderMemoryFields";
import ProviderTabFields from "./ProviderTabFields";

interface Props {
  config: LocalProviderConfig;
  onSave: (next: LocalProviderConfig) => void;
  onClose: () => void;
}

type ExtraFields = Omit<
  LocalProviderConfig,
  "kind" | "baseUrl" | "model" | "apiKey" | "sessionOnlyKey"
>;

function pickExtra(c: LocalProviderConfig, fallbackSearch: string): ExtraFields {
  return {
    autoSummarize: c.autoSummarize ?? false,
    summarizerModel: c.summarizerModel ?? "",
    contextLengthOverride: c.contextLengthOverride ?? 0,
    embeddingsMode: c.embeddingsMode ?? "none",
    voiceEndpoint: c.voiceEndpoint ?? "",
    searchEndpoint: c.searchEndpoint ?? fallbackSearch,
    capabilitiesCache: c.capabilitiesCache,
    capabilitiesUpdatedAt: c.capabilitiesUpdatedAt,
  };
}

const TABS: Array<{ kind: LocalProviderKind; key: string; Icon: typeof Globe }> = [
  { kind: "openrouter", key: "localChat.provider.tab_openrouter", Icon: Globe },
  { kind: "airunner", key: "localChat.provider.tab_airunner", Icon: Cpu },
  { kind: "ollama", key: "localChat.provider.tab_ollama", Icon: Terminal },
];

export default function ProviderSetupModal({ config, onSave, onClose }: Props) {
  const { t } = useTranslation();
  const [kind, setKind] = useState<LocalProviderKind>(config.kind);
  const [keysByKind, setKeysByKind] = useState<Record<LocalProviderKind, string>>(() => ({
    openrouter: "", airunner: "", ollama: "", [config.kind]: config.apiKey,
  }));
  const [urlsByKind, setUrlsByKind] = useState<Record<LocalProviderKind, string>>(() => ({
    ...DEFAULT_ENDPOINTS, [config.kind]: config.baseUrl || DEFAULT_ENDPOINTS[config.kind],
  }));
  const [modelsByKind, setModelsByKind] = useState<Record<LocalProviderKind, string>>(() => ({
    ...DEFAULT_MODELS, [config.kind]: config.model || DEFAULT_MODELS[config.kind],
  }));
  const [sessionOnlyKey, setSessionOnlyKey] = useState(config.sessionOnlyKey);
  const [extra, setExtra] = useState<ExtraFields>(() =>
    pickExtra({ ...config, searchEndpoint: config.searchEndpoint || loadSearchEndpoint() }, ""),
  );
  const [testing, setTesting] = useState(false);
  const [endpointError, setEndpointError] = useState("");
  const [probe, setProbe] = useState<DirectProbeResult | null>(null);
  const [copiedKey, setCopiedKey] = useState("");

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const draft: LocalProviderConfig = {
    ...extra,
    kind,
    baseUrl: urlsByKind[kind],
    model: modelsByKind[kind],
    apiKey: keysByKind[kind],
    sessionOnlyKey,
  };

  const setDraft = (next: LocalProviderConfig) => {
    setKind(next.kind);
    setKeysByKind((prev) => ({ ...prev, [next.kind]: next.apiKey }));
    setUrlsByKind((prev) => ({ ...prev, [next.kind]: next.baseUrl }));
    setModelsByKind((prev) => ({ ...prev, [next.kind]: next.model }));
    setSessionOnlyKey(next.sessionOnlyKey);
    setExtra(pickExtra(next, ""));
  };

  const handleTest = async () => {
    setTesting(true);
    setProbe(null);
    const result = await probeDirectProvider(draft);
    setProbe(result);
    if (result.ok) {
      const nextModel =
        result.models.length > 0 && !draft.model.trim() ? result.models[0] : draft.model;
      const hasCaps = Boolean(result.capabilities && result.capabilities.length > 0);
      if (nextModel !== draft.model || hasCaps) {
        setDraft({
          ...draft,
          model: nextModel,
          ...(hasCaps
            ? { capabilitiesCache: result.capabilities, capabilitiesUpdatedAt: new Date().toISOString() }
            : {}),
        });
      }
    }
    setTesting(false);
  };

  const handleSave = () => {
    const trimmedSearch = (draft.searchEndpoint ?? "").trim();
    const trimmedVoice = (draft.voiceEndpoint ?? "").trim();
    try {
      if (trimmedSearch) validateSearchEndpoint(trimmedSearch);
      if (trimmedVoice) validateCustomVoiceEndpoint(trimmedVoice);
    } catch (err) {
      setEndpointError(err instanceof Error ? err.message : "invalid endpoint");
      return;
    }
    saveSearchEndpoint(trimmedSearch);
    onSave({ ...draft, searchEndpoint: trimmedSearch, voiceEndpoint: trimmedVoice });
    onClose();
  };

  const copyText = (id: string, value: string) => {
    navigator.clipboard?.writeText(value).catch(() => {});
    setCopiedKey(id);
    setTimeout(() => setCopiedKey(""), 1600);
  };

  return (
    <div className={styles.modalBackdrop} role="dialog" aria-modal="true">
      <div className={styles.modalCard}>
        <h2 className={styles.modalTitle}>{t("localChat.provider.title")}</h2>
        <p className={styles.modalDesc}>{t("localChat.provider.desc")}</p>

        <div className={styles.tabs}>
          {TABS.map(({ kind: tabKind, key, Icon }) => (
            <button
              key={tabKind}
              type="button"
              className={`${styles.tabBtn} ${kind === tabKind ? styles.tabBtnActive : ""}`}
              onClick={() => {
                setProbe(null);
                setKind(tabKind);
              }}
            >
              <Icon size={14} style={{ verticalAlign: "-2px" }} /> {t(key)}
            </button>
          ))}
        </div>

        <ProviderTabFields draft={draft} setDraft={setDraft} copiedKey={copiedKey} onCopy={copyText} />

        <label className={styles.field}>
          <span>{t("localChat.provider.model_id_label")}</span>
          <input
            className={styles.input}
            value={draft.model}
            placeholder={DEFAULT_MODELS[kind]}
            onChange={(e) => setDraft({ ...draft, model: e.target.value })}
          />
        </label>

        {probe?.ok && probe.models.length > 0 && (
          <div className={styles.field}>
            <span>{t("localChat.provider.detected_models")}</span>
            <div className={styles.chips}>
              {probe.models.slice(0, 8).map((id) => (
                <button
                  key={id}
                  type="button"
                  className={styles.chip}
                  onClick={() => setDraft({ ...draft, model: id })}
                >
                  {id}
                </button>
              ))}
            </div>
          </div>
        )}

        <ProviderMemoryFields
          draft={draft}
          setDraft={(next) => {
            setDraft(next);
            setEndpointError("");
          }}
          probed={probe?.capabilities}
        />

        {probe && (
          <p role="status" style={{ fontSize: 13, color: probe.ok ? "#34d399" : "#fca5a5", margin: "0 0 10px" }}>
            {probe.message}
          </p>
        )}
        {endpointError && (
          <p role="alert" style={{ fontSize: 13, color: "#fca5a5" }}>
            {endpointError}
          </p>
        )}

        <div className={styles.modalFooter}>
          <button
            type="button"
            className={styles.ghostBtn}
            style={{ marginRight: "auto" }}
            disabled={testing}
            onClick={handleTest}
          >
            {testing ? t("localChat.provider.testing_btn") : t("localChat.provider.test_btn")}
          </button>
          <button type="button" className={styles.ghostBtn} onClick={onClose}>
            {t("localChat.provider.cancel_btn")}
          </button>
          <button type="button" className={styles.sendBtn} onClick={handleSave}>
            {t("localChat.provider.save_btn")}
          </button>
        </div>
      </div>
    </div>
  );
}
