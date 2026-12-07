import { useState } from "react";
import { Cpu, Globe, Terminal } from "lucide-react";
import { probeDirectProvider } from "../../local_workspace/directChatClient";
import { DEFAULT_ENDPOINTS, DEFAULT_MODELS } from "../../local_workspace/defaults";
import type {
  DirectProbeResult,
  LocalProviderConfig,
  LocalProviderKind,
} from "../../local_workspace/types";
import styles from "./LocalChatWorkspace.module.css";
import ProviderTabFields from "./ProviderTabFields";

interface Props {
  config: LocalProviderConfig;
  onSave: (next: LocalProviderConfig) => void;
  onClose: () => void;
}

export default function ProviderSetupModal({ config, onSave, onClose }: Props) {
  const [draft, setDraft] = useState<LocalProviderConfig>(config);
  const [testing, setTesting] = useState(false);
  const [probe, setProbe] = useState<DirectProbeResult | null>(null);
  const [copiedKey, setCopiedKey] = useState("");

  const switchKind = (kind: LocalProviderKind) => {
    setProbe(null);
    setDraft((prev) => ({
      ...prev,
      kind,
      baseUrl: DEFAULT_ENDPOINTS[kind],
      model: DEFAULT_MODELS[kind],
    }));
  };

  const handleTest = async () => {
    setTesting(true);
    setProbe(null);
    const result = await probeDirectProvider(draft);
    setProbe(result);
    if (result.ok && result.models.length > 0 && !draft.model.trim()) {
      setDraft((prev) => ({ ...prev, model: result.models[0] }));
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
        <h2 className={styles.modalTitle}>Connect Your AI Model</h2>
        <p className={styles.modalDesc}>
          Your browser talks directly to your chosen provider — Capsize never
          proxies your messages or stores your API keys.
        </p>

        <div className={styles.tabs}>
          <button
            type="button"
            className={`${styles.tabBtn} ${
              draft.kind === "openrouter" ? styles.tabBtnActive : ""
            }`}
            onClick={() => switchKind("openrouter")}
          >
            <Globe size={14} style={{ verticalAlign: "-2px" }} /> OpenRouter
          </button>
          <button
            type="button"
            className={`${styles.tabBtn} ${
              draft.kind === "airunner" ? styles.tabBtnActive : ""
            }`}
            onClick={() => switchKind("airunner")}
          >
            <Cpu size={14} style={{ verticalAlign: "-2px" }} /> AI Runner Local
          </button>
          <button
            type="button"
            className={`${styles.tabBtn} ${
              draft.kind === "ollama" ? styles.tabBtnActive : ""
            }`}
            onClick={() => switchKind("ollama")}
          >
            <Terminal size={14} style={{ verticalAlign: "-2px" }} /> Ollama
          </button>
        </div>

        <ProviderTabFields
          draft={draft}
          setDraft={setDraft}
          copiedKey={copiedKey}
          onCopy={copyText}
        />

        <label className={styles.field}>
          <span>Model ID</span>
          <input
            className={styles.input}
            value={draft.model}
            placeholder={DEFAULT_MODELS[draft.kind]}
            onChange={(e) => setDraft({ ...draft, model: e.target.value })}
          />
        </label>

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

        <div className={styles.modalFooter}>
          <button
            type="button"
            className={styles.ghostBtn}
            style={{ marginRight: "auto" }}
            disabled={testing}
            onClick={handleTest}
          >
            {testing ? "Testing…" : "Test Connection"}
          </button>
          <button type="button" className={styles.ghostBtn} onClick={onClose}>
            Cancel
          </button>
          <button
            type="button"
            className={styles.sendBtn}
            onClick={() => {
              onSave(draft);
              onClose();
            }}
          >
            Save &amp; Use
          </button>
        </div>
      </div>
    </div>
  );
}
