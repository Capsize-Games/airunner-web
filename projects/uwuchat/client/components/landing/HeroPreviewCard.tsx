import { useState } from "react";
import { Lock } from "lucide-react";
import styles from "./LandingPage.module.css";

export default function HeroPreviewCard() {
  const [mode, setMode] = useState<"airunner" | "openrouter">("airunner");
  const isLocal = mode === "airunner";

  return (
    <div className={styles.previewCard} aria-label="Interactive UwUChat preview">
      <div className={styles.previewHead}>
        <div className={styles.previewBot}>
          <div className={styles.previewAvatar} aria-hidden="true">
            <svg viewBox="0 0 512 512" width="22" height="22">
              <path
                d="M110 176v126c0 72 42 118 112 118 39 0 70-16 91-43 19 28 48 43 85 43 45 0 76-26 91-69l-48-17c-9 24-23 36-43 36-28 0-42-20-42-56V176h-57v131c0 43-24 68-62 68-43 0-67-28-67-75V176z"
                fill="#f6f3ff"
                transform="translate(-20 -30) scale(.94)"
              />
              <circle cx="198" cy="190" r="19" fill="#38bdf8" />
              <circle cx="314" cy="190" r="19" fill="#38bdf8" />
            </svg>
          </div>
          <div>
            <div className={styles.previewName}>UwU · AI Companion</div>
            <div className={styles.previewStatus}>
              {isLocal
                ? "AI Runner Engine · 127.0.0.1:8080"
                : "OpenRouter BYOK · Direct from browser"}
            </div>
          </div>
        </div>
        <div className={styles.modeToggle} role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={isLocal}
            className={`${styles.modeBtn} ${isLocal ? styles.modeBtnActive : ""}`}
            onClick={() => setMode("airunner")}
          >
            Local Engine
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={!isLocal}
            className={`${styles.modeBtn} ${!isLocal ? styles.modeBtnActive : ""}`}
            onClick={() => setMode("openrouter")}
          >
            OpenRouter
          </button>
        </div>
      </div>

      <div className={styles.previewBody}>
        <div className={styles.bubbleBot}>
          Hey! Ready to build a character or pick up our story? Everything lives
          right on your device — no account needed.
        </div>
        <div className={styles.bubbleUser}>
          {isLocal
            ? "Running locally on Capsize-Games/airunner — does anything leave my machine?"
            : "If I use my own OpenRouter key here on uwuchat.com, where are my chats saved?"}
        </div>
        <div className={styles.bubbleBot}>
          {isLocal
            ? "Nothing leaves your computer. Your model runs locally via AI Runner and your history stays on your drive."
            : "Strictly in your browser's localStorage. Requests go directly to OpenRouter — Capsize servers store 0 bytes of your chats or keys."}
        </div>
      </div>

      <div className={styles.previewFoot}>
        <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
          <Lock size={12} />
          {isLocal
            ? "100% offline capable"
            : "Zero Capsize server retention"}
        </span>
        <span>JSON export · 1-click wipe</span>
      </div>
    </div>
  );
}
