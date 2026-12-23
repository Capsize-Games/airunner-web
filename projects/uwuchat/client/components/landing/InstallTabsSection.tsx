import { useState } from "react";
import { Check, Copy, Cpu, Download, Globe, Laptop } from "lucide-react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { AIRUNNER_REPO_URL } from "../layout/publicShellConstants";
import styles from "./LandingPage.module.css";

const AIRUNNER_INSTALL_CMD =
  'git clone https://github.com/Capsize-Games/airunner && cd airunner && uv venv --python 3.13 .venv && uv pip install --python .venv/bin/python -e "./services[development]" -e ./native';
const AIRUNNER_RUN_CMD = ".venv/bin/airunner-headless --host 127.0.0.1 --port 8080";
const AIRUNNER_TOKEN_CMD = "cat ~/.local/share/airunner/config/loopback_token";
const DESKTOP_DEPS_CMD =
  "sudo apt-get install -y libsecp256k1-dev qt6-websockets-dev libtd-dev";
const DESKTOP_BUILD_CMD =
  'cmake -S . -B build && cmake --build build -j"$(nproc)"';

export default function InstallTabsSection() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [tab, setTab] = useState<"browser" | "engine" | "desktop">("desktop");
  const [copied, setCopied] = useState("");

  const copy = (id: string, text: string) => {
    navigator.clipboard?.writeText(text).catch(() => {});
    setCopied(id);
    setTimeout(() => setCopied(""), 1600);
  };

  const goChat = (e: { preventDefault(): void }) => {
    e.preventDefault();
    navigate("/chat");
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
        <span>
          {copied === id
            ? t("landingV2.install.copied")
            : t("landingV2.install.copy")}
        </span>
      </button>
    </div>
  );

  return (
    <section id="install" className={styles.section}>
      <div className={styles.container}>
        <div className={styles.sectionHeader}>
          <h2 className={styles.sectionTitle}>{t("landingV2.install.title")}</h2>
          <p className={styles.sectionSub}>{t("landingV2.install.subtitle")}</p>
        </div>

        <div className={styles.tabBar} role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={tab === "desktop"}
            className={`${styles.tabBtn} ${tab === "desktop" ? styles.tabBtnActive : ""}`}
            onClick={() => setTab("desktop")}
          >
            <Laptop size={15} /> {t("landingV2.install.tab_desktop")}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "browser"}
            className={`${styles.tabBtn} ${tab === "browser" ? styles.tabBtnActive : ""}`}
            onClick={() => setTab("browser")}
          >
            <Globe size={15} /> {t("landingV2.install.tab_browser")}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "engine"}
            className={`${styles.tabBtn} ${tab === "engine" ? styles.tabBtnActive : ""}`}
            onClick={() => setTab("engine")}
          >
            <Cpu size={15} /> {t("landingV2.install.tab_engine")}
          </button>
        </div>

        <div className={styles.card}>
          {tab === "browser" && (
            <>
              <h3 className={styles.cardTitle}>
                {t("landingV2.install.browser_title")}
              </h3>
              <p className={styles.cardText}>{t("landingV2.install.browser_desc")}</p>
              <div className={styles.heroActions} style={{ marginBottom: 0 }}>
                <a href="/chat" className={styles.btnPrimary} onClick={goChat}>
                  {t("landingV2.install.browser_open_chat")}
                </a>
                <a
                  href="https://openrouter.ai/keys"
                  target="_blank"
                  rel="noreferrer"
                  className={styles.btnSecondary}
                >
                  {t("landingV2.install.browser_get_key")}
                </a>
              </div>
            </>
          )}

          {tab === "engine" && (
            <>
              <h3 className={styles.cardTitle}>
                {t("landingV2.install.engine_title")}
              </h3>
              <p className={styles.cardText}>{t("landingV2.install.engine_desc")}</p>
              {renderCopy("ar-inst", AIRUNNER_INSTALL_CMD)}
              {renderCopy("ar-run", AIRUNNER_RUN_CMD)}
              {renderCopy("ar-tok", AIRUNNER_TOKEN_CMD)}
              <div className={styles.heroActions} style={{ marginBottom: 0 }}>
                <a href="/chat" className={styles.btnPrimary} onClick={goChat}>
                  {t("landingV2.install.engine_connect")}
                </a>
                <a
                  href={AIRUNNER_REPO_URL}
                  target="_blank"
                  rel="noreferrer"
                  className={styles.btnSecondary}
                >
                  {t("landingV2.install.engine_github")}
                </a>
              </div>
            </>
          )}

          {tab === "desktop" && (
            <>
              <h3 className={styles.cardTitle}>
                {t("landingV2.install.desktop_title")}
              </h3>
              <p className={styles.cardText}>{t("landingV2.install.desktop_desc")}</p>
              {renderCopy("dt-deps", DESKTOP_DEPS_CMD)}
              {renderCopy("dt-build", DESKTOP_BUILD_CMD)}
              <div className={styles.heroActions} style={{ marginBottom: 0 }}>
                <a
                  href="#"
                  className={styles.btnPrimary}
                  aria-describedby="dl-status"
                  onClick={(e) => e.preventDefault()}
                >
                  <Download size={16} /> {t("landingV2.install.desktop_download")}
                </a>
                <a
                  href="#"
                  className={styles.btnSecondary}
                  aria-describedby="dl-status"
                  onClick={(e) => e.preventDefault()}
                >
                  <Download size={16} /> {t("landingV2.install.desktop_download_deb")}
                </a>
              </div>
              <p id="dl-status" className={styles.cardText} style={{ fontSize: 13 }}>
                {t("landingV2.install.desktop_note")}
              </p>
            </>
          )}
        </div>
      </div>
    </section>
  );
}
