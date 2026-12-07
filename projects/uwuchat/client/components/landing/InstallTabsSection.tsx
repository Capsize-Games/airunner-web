import { useState } from "react";
import { Check, Copy, Cpu, Download, Globe, Laptop } from "lucide-react";
import {
  AIRUNNER_REPO_URL,
  DOWNLOAD_URL,
  GITHUB_URL,
} from "../layout/publicShellConstants";
import styles from "./LandingPage.module.css";

const AIRUNNER_INSTALL_CMD =
  "git clone https://github.com/Capsize-Games/airunner && cd airunner && uv venv --python 3.13 .venv && uv pip install --python .venv/bin/python -e ./services -e ./native";
const AIRUNNER_RUN_CMD = ".venv/bin/airunner-headless --host 127.0.0.1 --port 8080";
const AIRUNNER_TOKEN_CMD = "cat ~/.local/share/airunner/config/loopback_token";
const LOCAL_NODE_RUN_CMD =
  "git clone https://github.com/Capsize-Games/uwuchat-oss && cd uwuchat-oss && python -m projects.uwuchat.local_node";

export default function InstallTabsSection() {
  const [tab, setTab] = useState<"browser" | "engine" | "desktop">("browser");
  const [copied, setCopied] = useState("");

  const copy = (id: string, text: string) => {
    navigator.clipboard?.writeText(text).catch(() => {});
    setCopied(id);
    setTimeout(() => setCopied(""), 1600);
  };

  const renderCopy = (id: string, cmd: string) => (
    <div className={styles.codeRow}>
      <span>{cmd}</span>
      <button
        type="button"
        className={styles.copyBtn}
        onClick={() => copy(id, cmd)}
      >
        {copied === id ? <Check size={13} /> : <Copy size={13} />}
        <span>{copied === id ? "Copied" : "Copy"}</span>
      </button>
    </div>
  );

  return (
    <section id="install" className={styles.section}>
      <div className={styles.container}>
        <div className={styles.sectionHeader}>
          <h2 className={styles.sectionTitle}>Up and running in 60 seconds</h2>
          <p className={styles.sectionSub}>
            Start instantly in your browser, connect your own{" "}
            <strong>Capsize-Games/airunner</strong> local model engine, or
            install UwUChat Local Node on your computer.
          </p>
        </div>

        <div className={styles.tabBar} role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={tab === "browser"}
            className={`${styles.tabBtn} ${tab === "browser" ? styles.tabBtnActive : ""}`}
            onClick={() => setTab("browser")}
          >
            <Globe size={15} /> Instant Browser (OpenRouter / Local)
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "engine"}
            className={`${styles.tabBtn} ${tab === "engine" ? styles.tabBtnActive : ""}`}
            onClick={() => setTab("engine")}
          >
            <Cpu size={15} /> Local AI Engine (Capsize-Games/airunner)
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "desktop"}
            className={`${styles.tabBtn} ${tab === "desktop" ? styles.tabBtnActive : ""}`}
            onClick={() => setTab("desktop")}
          >
            <Laptop size={15} /> Install Local Node App
          </button>
        </div>

        <div className={styles.card}>
          {tab === "browser" && (
            <>
              <h3 className={styles.cardTitle}>
                Zero install. Zero account. Zero server storage.
              </h3>
              <p className={styles.cardText}>
                Open the browser workspace at <code>uwuchat.com/chat</code>,
                paste your OpenRouter API key (or point it to your local AI
                Runner engine on <code>127.0.0.1:8080</code>), and start
                chatting immediately. All characters, chats, and keys stay
                inside your browser&apos;s <code>localStorage</code>.
              </p>
              <div className={styles.heroActions} style={{ marginBottom: 0 }}>
                <a href="/chat" className={styles.btnPrimary}>
                  Open Browser Chat
                </a>
                <a
                  href="https://openrouter.ai/keys"
                  target="_blank"
                  rel="noreferrer"
                  className={styles.btnSecondary}
                >
                  Get an OpenRouter Key
                </a>
              </div>
            </>
          )}

          {tab === "engine" && (
            <>
              <h3 className={styles.cardTitle}>
                Run local models with Capsize-Games/airunner
              </h3>
              <p className={styles.cardText}>
                AI Runner is Capsize&apos;s Apache-2.0 headless local model
                engine (llama.cpp GGUF LLMs, art, speech). Once started, it
                serves an OpenAI-compatible API at{" "}
                <code>http://127.0.0.1:8080/v1</code> that works directly from{" "}
                <code>uwuchat.com/chat</code> or UwUChat Local Node.
              </p>
              {renderCopy("ar-inst", AIRUNNER_INSTALL_CMD)}
              {renderCopy("ar-run", AIRUNNER_RUN_CMD)}
              {renderCopy("ar-tok", AIRUNNER_TOKEN_CMD)}
              <div className={styles.heroActions} style={{ marginBottom: 0 }}>
                <a href="/chat" className={styles.btnPrimary}>
                  Connect in Browser Chat
                </a>
                <a
                  href={AIRUNNER_REPO_URL}
                  target="_blank"
                  rel="noreferrer"
                  className={styles.btnSecondary}
                >
                  Capsize-Games/airunner on GitHub
                </a>
              </div>
            </>
          )}

          {tab === "desktop" && (
            <>
              <h3 className={styles.cardTitle}>
                Install UwUChat Local Node (offline SQLite + encrypted backups)
              </h3>
              <p className={styles.cardText}>
                Linux build 0.1.0 is published on GitHub Releases as an
                AppImage, or run straight from source on Python 3.13. Windows
                and macOS packages are not published yet.
              </p>
              {renderCopy("ln-run", LOCAL_NODE_RUN_CMD)}
              <div className={styles.heroActions} style={{ marginBottom: 0 }}>
                <a
                  href={DOWNLOAD_URL}
                  className={styles.btnPrimary}
                  aria-describedby="dl-status"
                >
                  <Download size={16} /> Download Linux AppImage (0.1.0)
                </a>
                <a
                  href={GITHUB_URL}
                  target="_blank"
                  rel="noreferrer"
                  className={styles.btnSecondary}
                >
                  Source Code on GitHub
                </a>
              </div>
              <p id="dl-status" className={styles.cardText} style={{ fontSize: 13 }}>
                The Linux build is published on GitHub Releases. Windows and
                macOS builds are not published yet.
              </p>
            </>
          )}
        </div>
      </div>
    </section>
  );
}
