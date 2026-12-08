import { useEffect, useState } from "react";
import { Cpu, Globe, Terminal } from "lucide-react";
import { useTranslation } from "react-i18next";
import { probeDirectProvider } from "../../local_workspace/directChatClient";
import { validateSearchEndpoint } from "../../local_workspace/fetchGuard";
import { DEFAULT_ENDPOINTS, DEFAULT_MODELS } from "../../local_workspace/defaults";
import type {
  DirectProbeResult,
  LocalProviderConfig,
  LocalProviderKind,
} from "../../local_workspace/types";
import styles from "./LocalChatWorkspace.module.css";
import ProviderMemoryFields from "./ProviderMemoryFields";
import ProviderTabFields from "./ProviderTabFields";

interface Props {
  config: LocalProviderConfig;
  onSave: (next: LocalProviderConfig) => void;
  onClose: () => void;
}

export default function ProviderSetupModal({ config, onSave, onClose }: Props) {
  const { t } = useTranslation();
  const [kind, setKind] = useState<LocalProviderKind>(config.kind);
  const [keysByKind, setKeysByKind] = useState<Record<LocalProviderKind, string>>(
    () => ({
      openrouter: "",
      airunner: "",
      ollama: "",
      [config.kind]: config.apiKey,
    }),
  );
  const [urlsByKind, setUrlsByKind] = useState<Record<LocalProviderKind, string>>(
    () => ({
      ...DEFAULT_ENDPOINTS,
      [config.kind]: config.baseUrl || DEFAULT_ENDPOINTS[config.kind],
    }),
  );
  const [modelsByKind, setModelsByKind] = useState<
    Record<LocalProviderKind, string>
  >(() => ({
    ...DEFAULT_MODELS,
    [config.kind]: config.model || DEFAULT_MODELS[config.kind],
  }));
  const [sessionOnlyKey, setSessionOnlyKey] = useState<boolean>(
    config.sessionOnlyKey,
  );
  const [testing, setTesting] = useState(false);
  const [searchEndpoint, setSearchEndpoint] = useState<string>(() => {
    try {
      return window.localStorage.getItem("uwuchat_local_v1_search") ?? "";
    } catch {
      return "";
    }
  });
  const [searchError, setSearchError] = useState("");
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
  };

  const switchKind = (nextKind: LocalProviderKind) => {
    setProbe(null);
    setKind(nextKind);
  };

  const handleTest = async () => {
    setTesting(true);
    setProbe(null);
    const result = await probeDirectProvider(draft);
    setProbe(result);
    if (result.ok && result.models.length > 0 && !draft.model.trim()) {
      setModelsByKind((prev) => ({ ...prev, [kind]: result.models[0] }));
    }
    if (result.ok && result.capabilities && result.capabilities.length > 0) {
      setDraft({
        ...draft,
        capabilitiesCache: result.capabilities,
        capabilitiesUpdatedAt: new Date().toISOString(),
      });
    }
    setTesting(false);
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
          <button
            type="button"
            className={`${styles.tabBtn} ${
              kind === "openrouter" ? styles.tabBtnActive : ""
            }`}
            onClick={() => switchKind("openrouter")}
          >
            <Globe size={14} style={{ verticalAlign: "-2px" }} />{" "}
            {t("localChat.provider.tab_openrouter")}
          </button>
          <button
            type="button"
            className={`${styles.tabBtn} ${
              kind === "airunner" ? styles.tabBtnActive : ""
            }`}
            onClick={() => switchKind("airunner")}
          >
            <Cpu size={14} style={{ verticalAlign: "-2px" }} />{" "}
            {t("localChat.provider.tab_airunner")}
          </button>
          <button
            type="button"
            className={`${styles.tabBtn} ${
              kind === "ollama" ? styles.tabBtnActive : ""
            }`}
            onClick={() => switchKind("ollama")}
          >
            <Terminal size={14} style={{ verticalAlign: "-2px" }} />{" "}
            {t("localChat.provider.tab_ollama")}
          </button>
        </div>

        <ProviderTabFields
          draft={draft}
          setDraft={setDraft}
          copiedKey={copiedKey}
          onCopy={copyText}
        />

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
          setDraft={setDraft}
          probed={probe?.capabilities}
        />

        {probe && (
          <p
            role="status"
            style={{
              fontSize: 13,
              color: probe.ok ? "#34d399" : "#fca5a5",
              margin: "0 0 10px",
            }}
          >
            {probe.message}
          </p>
        )}

        <label className={styles.field}>
          <span>{t("localChat.provider.search_endpoint_label")}</span>
          <input
            className={styles.input}
            value={searchEndpoint}
            placeholder="https://search.example.com/api"
            onChange={(e) => {
              setSearchEndpoint(e.target.value);
              setSearchError("");
            }}
          />
          <span className={styles.modalDesc}>
            {t("localChat.provider.search_endpoint_desc")}
          </span>
        </label>
        {searchError && (
          <p role="alert" style={{ fontSize: 13, color: "#fca5a5" }}>
            {searchError}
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
            {testing
              ? t("localChat.provider.testing_btn")
              : t("localChat.provider.test_btn")}
          </button>
          <button type="button" className={styles.ghostBtn} onClick={onClose}>
            {t("localChat.provider.cancel_btn")}
          </button>
          <button
            type="button"
            className={styles.sendBtn}
            onClick={() => {
              const trimmed = searchEndpoint.trim();
              if (trimmed) {
                try {
                  validateSearchEndpoint(trimmed);
                } catch (err) {
                  setSearchError(
                    err instanceof Error ? err.message : "invalid endpoint",
                  );
                  return;
                }
                try {
                  window.localStorage.setItem("uwuchat_local_v1_search", trimmed);
                } catch {
                  // Ignore storage exceptions.
                }
              } else {
                try {
                  window.localStorage.removeItem("uwuchat_local_v1_search");
                } catch {
                  // Ignore storage exceptions.
                }
              }
              onSave(draft);
              onClose();
            }}
          >
            {t("localChat.provider.save_btn")}
          </button>
        </div>
      </div>
    </div>
  );
}
