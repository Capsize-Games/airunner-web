/**
 * UwUChat — Privacy Policy page (/privacy).
 * Last updated: 2026-12-07
 */

import { useTranslation } from "react-i18next";
import ReactMarkdown from "react-markdown";
import { PublicShell } from "../layout/PublicShell";
import styles from "./LegalPage.module.css";
import { GFM_PLUGINS } from "../../utils/markdownPlugins";

const EFFECTIVE_DATE = "December 7, 2026";

const PRIVACY_CONTENT = `
# Privacy Policy

**Effective date:** ${EFFECTIVE_DATE}
**Last updated:** ${EFFECTIVE_DATE}

Capsize LLC ("we," "us," or "our") builds and distributes UwUChat, free open-source software (Apache-2.0) available on **uwuchat.com** and for local installation. We are committed to **minimal data collection and zero server-side retention of your conversations**.

---

## 1. Zero-Retention Architecture (How Your Data Works)

UwUChat is designed so Capsize LLC does **not** need — and does **not** collect — user accounts, passwords, payment cards, chat logs, character personas, or API keys:

| Mode | Where chats & characters live | What Capsize LLC receives |
|---|---|---|
| **Browser Mode (\`uwuchat.com/chat\`)** | Strictly inside your browser: chats, characters, memories, thread summaries, drafts, and attachments in \`IndexedDB\` (\`uwuchat-local\` database); avatar images in a separate browser \`IndexedDB\` store (\`uwuchat-local-media\`); small scalar preferences and provider settings/keys in \`localStorage\`, with optional \`sessionStorage\` for tab-only API keys | **Nothing.** Zero chats, zero characters, zero API keys, zero accounts. |
| **Local Installation (Local Node + \`Capsize-Games/airunner\`)** | Strictly on your own device (local SQLite & OS keyring / encrypted local storage) | **Nothing.** Runs offline-first with zero telemetry. |
| **Public Website Visits (\`uwuchat.com\`)** | Static web assets delivered via CDN | Minimal, ephemeral edge/CDN operational security logs only (see Section 2). |

---

## 2. Minimal Operational Information We Handle

To keep \`uwuchat.com\` fast, reachable, and protected against denial-of-service attacks, our hosting and CDN infrastructure (e.g., Cloudflare) automatically processes standard network connection metadata (such as transient IP addresses, HTTP status codes, and TLS handshake metadata) solely for security, routing, and DDoS mitigation.

- **No advertising cookies or trackers:** We do not set advertising cookies, do not run third-party behavioral analytics, do not use cross-site tracking pixels, and do not sell or share personal data.
- **Bare-minimum retention:** Infrastructure security logs are retained only for the shortest operational window necessary to maintain site reliability and security (typically days, never permanently).
- **Direct support emails:** If you voluntarily email \`contact@uwuchat.com\` or \`privacy@uwuchat.com\`, we keep your correspondence only as long as needed to respond and satisfy legal obligations.

---

## 3. Direct-to-Provider AI Traffic (BYOK & Local Models)

UwUChat is client software. It does **not** proxy your AI conversations through Capsize servers:

- **OpenRouter (Bring Your Own Key):** When you enter your own OpenRouter API key in Browser Mode, your browser sends requests **directly** to \`https://openrouter.ai/api/v1\`. OpenRouter and its upstream model providers process your prompts under OpenRouter's own Privacy Policy and Terms of Service. Your key stays in your browser's \`localStorage\` (or \`sessionStorage\` if you enable tab-only storage) and is never sent to Capsize LLC.
- **Local AI Engines (\`Capsize-Games/airunner\` or Ollama):** When you connect to \`127.0.0.1\` (or your LAN), all inference stays on your own hardware and never leaves your network.
- **Optional Web Search (\`/search\`):** Off by default. If you configure your own CORS-enabled search endpoint in Provider Setup, your browser sends only your query to that endpoint under its own policy. Characters need explicit per-character tool permission before \`/search\` may run; denied queries send zero network requests.
- **Optional Encrypted Sync:** Off by default. Sync exports passphrase-encrypted backups (WebCrypto PBKDF2-SHA256 + AES-256-GCM) or pairs with your own Local Node over loopback (\`http://127.0.0.1:8188\`, one-time pairing code). Nothing syncs before you enable it.

---

## 4. Client-Side Safety & Local Controls

- **Age & AI Disclosure Acknowledgement:** Your 18+ and AI-disclosure confirmation in \`/chat\` is stored strictly in your browser's \`localStorage\` (alongside small scalar preferences and provider settings/keys), while chats, characters, memories, summaries, drafts, and attachments live in \`IndexedDB\` — never on Capsize servers.
- **Per-Character Memories:** Facts you save in a character's Memory panel and rolling thread summaries live strictly in your browser's \`IndexedDB\` (\`uwuchat-local\`) and are never injected into another character's thread. Optional automatic summarization is off by default and, when enabled, sends overflow text to your own configured provider (spending your key/credits) — never to Capsize LLC.
- **Client-Side Crisis Resources:** Lightweight crisis-support banners run exclusively inside your browser without transmitting or logging any text.
- **Optional Self-Hosted / Legacy Accounts:** If you run UwUChat Local Node locally, your SQLite database uses authenticated encryption at rest (HKDF-SHA256 + AES-256-GCM) and post-quantum sealed embeddings (ML-KEM-1024 + AES-256-GCM) under keys you control on your device.

---

## 5. What We Do NOT Do

- We do **not** require user accounts, emails, or payment cards to use UwUChat.
- We do **not** collect, view, log, or train AI models on your conversations.
- We do **not** sell, rent, or share personal data with data brokers or advertisers.

---

## 6. Your Privacy Rights (GDPR, UK GDPR, CCPA/CPRA, Colorado CPA)

Because Capsize LLC does not store your Browser Mode chats, characters, or keys, you have immediate, direct control on your own device:

- **Access & Portability:** Export all browser-local characters and chat history as JSON at any time from \`/chat\` or [Your Data & Privacy Controls](/data-request).
- **Erasure ("Right to be Forgotten"):** Permanently wipe all UwUChat data from your browser in one click from \`/chat\` or [Your Data & Privacy Controls](/data-request), or by clearing site storage in your browser settings.
- **EU / UK / Colorado / California Residents:** If you have any privacy inquiry (including regarding legacy accounts or direct email correspondence), contact **privacy@uwuchat.com**. We respond within **30 days** (GDPR Art. 12 / C.R.S. § 6-1-1301). EU/UK residents may also lodge a complaint with their local data protection authority.

---

## 7. Children's Privacy (18+ Only)

UwUChat is strictly intended for adults **18 years of age or older**. We do not knowingly collect personal data from anyone under 18. If you believe a minor has sent us personal information via email or a legacy account, contact **privacy@uwuchat.com** and we will delete it promptly.

---

## 8. Changes to This Policy

We may update this Privacy Policy to reflect changes in the software or applicable law. Updates will be posted on this page with a revised "Last updated" date.

---

## 9. Contact

**Capsize LLC** — Colorado, United States
Privacy & Data Requests: **privacy@uwuchat.com**
General & Security: **contact@uwuchat.com**
`;

export default function PrivacyPolicy() {
  const { t, i18n } = useTranslation();
  const notice = t("legal.english_binding_notice");
  const showNotice = i18n.resolvedLanguage !== "en" && Boolean(notice);

  return (
    <PublicShell stickyFooter={false}>
      <div className={styles.page}>
        <article className={`${styles.card} ${styles.prose}`}>
          {showNotice && <div className={styles.infoBox}>{notice}</div>}
          <ReactMarkdown remarkPlugins={GFM_PLUGINS}>
            {PRIVACY_CONTENT}
          </ReactMarkdown>
        </article>
      </div>
    </PublicShell>
  );
}
