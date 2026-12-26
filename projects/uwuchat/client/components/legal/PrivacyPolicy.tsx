/**
 * UwUChat — Privacy Policy page (/privacy).
 * Last updated: 2026-12-25
 */

import { useTranslation } from "react-i18next";
import ReactMarkdown from "react-markdown";
import { PublicShell } from "../layout/PublicShell";
import styles from "./LegalPage.module.css";
import { GFM_PLUGINS } from "../../utils/markdownPlugins";

const EFFECTIVE_DATE = "December 25, 2026";

const PRIVACY_CONTENT = `
# Privacy Policy

**Effective date:** ${EFFECTIVE_DATE}
**Last updated:** ${EFFECTIVE_DATE}

Capsize LLC ("we," "us," or "our") builds and distributes UwUChat for Android, Linux, Windows, and web (**uwuchat.com**). UwUChat is local-first: your keys, direct messages, feeds, Knowledge Vault, and offline AI history live on your own device unless you explicitly enable optional cloud sync or purchase UwUChat Pro.

---

## 1. Where Your Data Lives

| Surface | Stored on your device | Sent to Capsize LLC |
|---|---|---|
| **Android & Desktop apps (Free)** | Nostr keys, local SQLite messages, feeds, AI history, PDF vault, offline maps. | None for local use. App update checks fetch \`latest.json\` over HTTPS. |
| **Web Chat (\`uwuchat.com/chat\`)** | Browser \`IndexedDB\` (\`uwuchat-local\`, \`uwuchat-local-media\`) and \`localStorage\`/\`sessionStorage\` for provider keys and preferences. | None. Prompts go directly to your chosen provider (e.g., OpenRouter or local AI Runner). |
| **Optional UwUChat Pro** | Local encryption keys stay on your device. | Account email/handle, NIP-05 mapping, Stripe subscription status, and client-encrypted sync blobs. |

---

## 2. Website Operations & Cookie-Free Stats

- **No ad networks or tracking SDKs:** UwUChat apps ship without Firebase, Google Analytics, Meta SDK, or third-party ad trackers.
- **First-party download counter:** Public pages on \`uwuchat.com\` send aggregate, cookie-free page and download counters to our own collector at \`stats.capsize.online\` without cross-site tracking or behavioral profiles.
- **Edge security logs:** Hosting and CDN infrastructure (Cloudflare and our origin server) process transient IP addresses and HTTP metadata strictly for routing and DDoS protection.
- **Direct support emails:** If you voluntarily email \`contact@uwuchat.com\` or \`privacy@uwuchat.com\`, we keep your correspondence only as long as needed to respond and satisfy legal obligations.

---

## 3. Payments & Third-Party Networks

- **Stripe billing (UwUChat Pro & Tips):** Paid subscriptions and voluntary Stripe tips are processed by Stripe. Capsize LLC receives payment status, subscription SKU, and billing metadata, never raw card numbers.
- **Open protocols:** When you connect to Nostr relays, Bluesky, Mastodon/Fediverse, Lemmy, Farcaster, Matrix, or external RSS feeds, your client talks directly to those servers under their respective policies.
- **External AI providers (BYOK):** If you enter an OpenRouter or custom endpoint key, requests go directly from your device to that provider. Local GGUF models (such as Qwen3 4B) run completely offline.

---

## 4. Client-Side Safety & Your Rights (GDPR, UK GDPR, CCPA/CPRA, Colorado CPA)

- **Export & Erasure:** Export encrypted \`.uwubackup\` or browser JSON backups, or clear all local data at any time from your app, \`/chat\`, or [Your Data & Privacy Controls](/data-request).
- **Optional Capsize Accounts:** See [Account & Data Deletion](/account-deletion) or email **privacy@uwuchat.com**. We respond within **30 days** (GDPR Art. 12 / C.R.S. § 6-1-1301).
- **Children's Privacy:** UwUChat web companion chat is intended for adults 18+. See our [Child Safety Standards](/child-safety) or report safety issues to **safety@capsize.online**.

---

## 5. Contact

**Capsize LLC** — Colorado, United States
Privacy & Data Requests: **privacy@uwuchat.com**
General & Security: **contact@uwuchat.com**
Child Safety: **safety@capsize.online**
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
