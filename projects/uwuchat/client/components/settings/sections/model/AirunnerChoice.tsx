import { useEffect, useRef, useState } from "react";
import styles from "./ModelChoice.module.css";

const START_CMD = "airunner-headless --host 127.0.0.1 --port 8080";
const REPO_URL = "https://github.com/Capsize-Games/airunner";

interface Props {
  baseUrl: string;
  setBaseUrl: (v: string) => void;
  model: string;
  setModel: (v: string) => void;
  apiKey: string;
  setApiKey: (v: string) => void;
  models: string[];
  found: boolean | null;
  probeCode: string;
  busy: boolean;
  onCheck: (url: string, token: string) => void;
}

export default function AirunnerChoice(props: Props) {
  const { baseUrl, setBaseUrl, model, setModel, apiKey, setApiKey } = props;
  const { models, found, probeCode, busy, onCheck } = props;
  const [copied, setCopied] = useState(false);
  const tried = useRef(false);

  useEffect(() => {
    if (tried.current) return;
    tried.current = true;
    onCheck(baseUrl || "http://127.0.0.1:8080/v1", apiKey);
  }, [apiKey, baseUrl, onCheck]);

  const copyCmd = () => {
    navigator.clipboard?.writeText(START_CMD).catch(() => {});
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  return (
    <div className={styles.fields}>
      <p className={styles.hint}>
        Runs locally on your hardware with{" "}
        <a href={REPO_URL} target="_blank" rel="noreferrer">
          Capsize-Games/airunner
        </a>{" "}
        (llama.cpp, local GGUF models, art, voice). Your chats stay on your
        device.
      </p>
      <label className={styles.field}>
        <span>AI Runner address</span>
        <input
          value={baseUrl}
          placeholder="http://127.0.0.1:8080/v1"
          onChange={(e) => setBaseUrl(e.target.value)}
        />
      </label>
      <label className={styles.field}>
        <span>Loopback token / API key (auto-detected on this computer)</span>
        <input
          type="password"
          value={apiKey}
          autoComplete="off"
          placeholder="Optional — auto-read from ~/.local/share/airunner"
          onChange={(e) => setApiKey(e.target.value)}
        />
      </label>
      <button
        type="button"
        disabled={busy}
        onClick={() => onCheck(baseUrl || "http://127.0.0.1:8080/v1", apiKey)}
      >
        {busy ? "Checking…" : "Check AI Runner"}
      </button>
      {found === true && (
        <label className={styles.field}>
          <span>Model</span>
          <input
            value={model || models[0] || "airunner"}
            onChange={(e) => setModel(e.target.value)}
          />
        </label>
      )}
      {found === false && (
        <div className={styles.hint}>
          <p>
            {probeCode === "auth_required"
              ? "AI Runner answered, but asked for its loopback token."
              : "AI Runner was not found at that address yet."}
          </p>
          <code>{START_CMD}</code>{" "}
          <button type="button" onClick={copyCmd}>
            {copied ? "Copied" : "Copy"}
          </button>
        </div>
      )}
    </div>
  );
}
