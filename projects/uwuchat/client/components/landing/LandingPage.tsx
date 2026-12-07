import { useState } from "react";
import {
  Check,
  CheckCircle2,
  Copy,
  Cpu,
  Download,
  Globe,
  HardDrive,
  HeartHandshake,
  KeyRound,
  MessageSquare,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { useNavigate } from "react-router-dom";
import { PublicShell } from "../layout/PublicShell";
import {
  AIRUNNER_REPO_URL,
  DONATE_ETH_ADDRESS,
  DOWNLOAD_URL,
  GITHUB_URL,
} from "../layout/publicShellConstants";
import HeroPreviewCard from "./HeroPreviewCard";
import InstallTabsSection from "./InstallTabsSection";
import styles from "./LandingPage.module.css";

const FEATURES = [
  {
    icon: KeyRound,
    title: "Zero Accounts & Zero Subscriptions",
    text: "No sign-up wall, no credit card, no tiers, and no message caps. Bring your own OpenRouter key or run locally for free.",
  },
  {
    icon: HardDrive,
    title: "Zero Server Data Retention",
    text: "In browser mode, chats, characters, and keys stay strictly in your browser's localStorage. Capsize servers never see or store them.",
  },
  {
    icon: Cpu,
    title: "Local Models via Capsize-Games/airunner",
    text: "Connect directly to your own AI Runner local engine (or Ollama) on 127.0.0.1 for fully offline, private inference on your GPU/CPU.",
  },
  {
    icon: ShieldCheck,
    title: "Open Source & Fully Exportable",
    text: "Licensed under Apache-2.0. Export all characters and conversations as JSON anytime, or wipe all local browser data in one click.",
  },
];

export default function LandingPage() {
  const navigate = useNavigate();
  const [copiedEth, setCopiedEth] = useState(false);

  const copyEth = () => {
    navigator.clipboard?.writeText(DONATE_ETH_ADDRESS).catch(() => {});
    setCopiedEth(true);
    setTimeout(() => setCopiedEth(false), 1800);
  };

  return (
    <PublicShell stickyFooter={false}>
      <div className={styles.page}>
        <section className={styles.container}>
          <div className={styles.hero}>
            <div>
              <div className={styles.eyebrow}>
                <Sparkles size={13} />
                <span>Free · Open Source (Apache-2.0) · Zero Accounts</span>
              </div>
              <h1 className={styles.title}>
                Private AI companions that actually belong to you.
              </h1>
              <p className={styles.lead}>
                Chat immediately on <strong>uwuchat.com</strong> with your own
                OpenRouter key — with everything saved locally in your browser —
                or install locally with{" "}
                <strong>Capsize-Games/airunner</strong> for 100% offline
                privacy. Free forever. No accounts. No subscriptions.
              </p>
              <div className={styles.heroActions}>
                <a
                  href="/chat"
                  className={styles.btnPrimary}
                  onClick={(e) => {
                    e.preventDefault();
                    navigate("/chat");
                  }}
                >
                  <MessageSquare size={16} /> Launch in Browser
                </a>
                <a href="#install" className={styles.btnSecondary}>
                  <Download size={16} /> Install Locally
                </a>
              </div>
              <div className={styles.heroMeta}>
                <span className={styles.heroMetaItem}>
                  <CheckCircle2 size={14} color="#34d399" /> 0 bytes stored on
                  Capsize servers
                </span>
                <span className={styles.heroMetaItem}>
                  <CheckCircle2 size={14} color="#34d399" /> Works with
                  OpenRouter &amp; AI Runner
                </span>
                <span className={styles.heroMetaItem}>
                  <CheckCircle2 size={14} color="#34d399" /> 18+ entertainment
                  tool
                </span>
              </div>
            </div>
            <HeroPreviewCard />
          </div>
        </section>

        <section className={styles.section}>
          <div className={styles.container}>
            <div className={styles.sectionHeader}>
              <h2 className={styles.sectionTitle}>Two ways to run UwUChat</h2>
              <p className={styles.sectionSub}>
                Use the sleek web workspace with zero installation, or run
                everything locally on your own computer. Both are completely
                free.
              </p>
            </div>
            <div className={styles.grid2}>
              <div className={`${styles.card} ${styles.cardAccent}`}>
                <span className={styles.cardIcon}>
                  <Globe size={18} />
                </span>
                <h3 className={styles.cardTitle}>
                  In Your Browser (uwuchat.com/chat)
                </h3>
                <p className={styles.cardText}>
                  No account, no login, no server database. Your browser talks
                  directly to OpenRouter (using your own API key) or to your
                  local AI Runner engine.
                </p>
                <ul className={styles.checkList}>
                  <li>
                    <CheckCircle2 size={15} color="#38bdf8" /> All chats &amp;
                    characters stored in browser localStorage
                  </li>
                  <li>
                    <CheckCircle2 size={15} color="#38bdf8" /> Optional
                    tab-only key storage (sessionStorage)
                  </li>
                  <li>
                    <CheckCircle2 size={15} color="#38bdf8" /> One-click JSON
                    export, import, and permanent wipe
                  </li>
                </ul>
              </div>

              <div className={styles.card}>
                <span className={styles.cardIcon}>
                  <Cpu size={18} />
                </span>
                <h3 className={styles.cardTitle}>
                  Installed Locally (Local Node + AI Runner)
                </h3>
                <p className={styles.cardText}>
                  Run UwUChat Local Node alongside{" "}
                  <a
                    href={AIRUNNER_REPO_URL}
                    target="_blank"
                    rel="noreferrer"
                    style={{ color: "#7dd3fc" }}
                  >
                    Capsize-Games/airunner
                  </a>{" "}
                  for local GGUF models, offline SQLite history, encrypted
                  backups, and optional Nostr social keys.
                </p>
                <ul className={styles.checkList}>
                  <li>
                    <CheckCircle2 size={15} color="#a78bfa" /> Runs 100%
                    offline on your own hardware
                  </li>
                  <li>
                    <CheckCircle2 size={15} color="#a78bfa" /> First-class AI
                    Runner Engine &amp; Ollama support
                  </li>
                  <li>
                    <CheckCircle2 size={15} color="#a78bfa" /> Passphrase
                    encrypted backups &amp; OS-keyring secrets
                  </li>
                </ul>
              </div>
            </div>
          </div>
        </section>

        <section className={styles.section}>
          <div className={styles.container}>
            <div className={styles.sectionHeader}>
              <h2 className={styles.sectionTitle}>
                Zero data retention by architecture
              </h2>
              <p className={styles.sectionSub}>
                We designed UwUChat so Capsize LLC cannot read, sell, lose, or
                be compelled to hand over your conversations — because we never
                collect them in the first place.
              </p>
            </div>
            <div className={styles.grid2}>
              {FEATURES.map((item) => {
                const Icon = item.icon;
                return (
                  <div key={item.title} className={styles.card}>
                    <span className={styles.cardIcon}>
                      <Icon size={18} />
                    </span>
                    <h3 className={styles.cardTitle}>{item.title}</h3>
                    <p className={styles.cardText}>{item.text}</p>
                  </div>
                );
              })}
            </div>
          </div>
        </section>

        <InstallTabsSection />

        <section id="get-it" className={styles.section}>
          <div className={styles.container}>
            <div className={styles.grid2}>
              <div className={styles.card}>
                <span className={styles.cardIcon}>
                  <HeartHandshake size={18} />
                </span>
                <h3 className={styles.cardTitle}>
                  Free, Open Source &amp; Donation-Supported
                </h3>
                <p className={styles.cardText}>
                  UwUChat is licensed under Apache-2.0. There are no paid
                  accounts or subscriptions — development is supported by
                  voluntary community donations.
                </p>
                <div className={styles.codeRow}>
                  <span className={styles.donateCode}>
                    ETH: {DONATE_ETH_ADDRESS}
                  </span>
                  <button
                    type="button"
                    className={styles.copyBtn}
                    onClick={copyEth}
                  >
                    {copiedEth ? <Check size={13} /> : <Copy size={13} />}
                    <span>{copiedEth ? "Copied" : "Copy"}</span>
                  </button>
                </div>
                <div className={styles.heroActions} style={{ marginBottom: 0 }}>
                  <a
                    href={GITHUB_URL}
                    target="_blank"
                    rel="noreferrer"
                    className={styles.btnSecondary}
                  >
                    UwUChat Source on GitHub
                  </a>
                  <a href={DOWNLOAD_URL} className={styles.btnSecondary}>
                    Linux Release (0.1.0)
                  </a>
                </div>
              </div>

              <div className={styles.card}>
                <h3 className={styles.cardTitle}>Honest Limits</h3>
                <ul className={styles.checkList}>
                  <li>
                    <CheckCircle2 size={15} color="#94a3b8" /> Browser mode
                    stores data in your browser&apos;s localStorage — export a
                    JSON backup before clearing site data.
                  </li>
                  <li>
                    <CheckCircle2 size={15} color="#94a3b8" /> When using
                    OpenRouter, your prompts go directly to OpenRouter and are
                    governed by OpenRouter&apos;s terms and billing.
                  </li>
                  <li>
                    <CheckCircle2 size={15} color="#94a3b8" /> Local models
                    require capable hardware; Windows &amp; macOS desktop
                    bundles are not published yet.
                  </li>
                  <li>
                    <CheckCircle2 size={15} color="#94a3b8" /> Characters are AI
                    software for 18+ entertainment only — never a substitute for
                    professional advice.
                  </li>
                </ul>
              </div>
            </div>
          </div>
        </section>
      </div>
    </PublicShell>
  );
}
