/**
 * UwUChat — Terms of Service page (/terms).
 * Last updated: 2026-12-25
 */

import { useTranslation } from "react-i18next";
import ReactMarkdown from "react-markdown";
import { PublicShell } from "../layout/PublicShell";
import styles from "./LegalPage.module.css";
import { GFM_PLUGINS } from "../../utils/markdownPlugins";

const EFFECTIVE_DATE = "December 25, 2026";

const TOS_CONTENT = `
# Terms of Service

**Effective date:** ${EFFECTIVE_DATE}
**Last updated:** ${EFFECTIVE_DATE}

These Terms of Service ("Terms") govern your access to and use of **uwuchat.com**, the UwUChat applications for Android, Linux, Windows, and web, and optional UwUChat Pro services operated by **Capsize LLC**, a Colorado limited liability company ("Capsize," "we," "us," or "our"). By accessing or using UwUChat, you agree to these Terms.

---

## 1. Free Core Software & Optional UwUChat Pro

- **Free Core:** Local encrypted messaging, open-protocol feeds, and offline on-device AI are provided free of charge without requiring a Capsize account.
- **UwUChat Pro Subscriptions:** Optional paid plans ($4.99/month or $39/year via Stripe) provide Capsize Cloud Sync, private Nostr relay access, Blossom media hosting, a verified \`@capsize.online\` handle, and starter Cloud AI and Art credits. Subscriptions renew automatically until canceled. You may cancel anytime; cancellation stops future renewals while preserving your local keys and data.
- **Voluntary Tips:** One-time Stripe or cryptocurrency tips are non-refundable contributions supporting development and do not purchase warranties or a service SLA.

---

## 2. Age & Mandatory AI Disclosure

- UwUChat Web Companion (\`/chat\`) is strictly for adults **18 years of age or older**.
- All AI characters and assistants in UwUChat are **artificial intelligence software** — fictional, non-sentient, and not licensed medical, mental-health, legal, financial, or emergency professionals (EU AI Act Regulation 2024/1689, Article 50).
- **Crisis Resources:** If you are in crisis, call or text **988** (US/Canada), text **HOME** to **741741** (US/Canada) or **85258** (UK), visit https://www.iasp.info/resources/Crisis_Centres/, or call local emergency services.

---

## 3. Local Keys, Backups & Third-Party Providers

UwUChat is local-first client software. You are solely responsible for backing up your private keys and local databases, and for complying with the terms of any external Nostr relay, Bluesky, Mastodon, Lemmy, Farcaster, Matrix, OpenRouter, or other third-party provider you connect.

---

## 4. Prohibited Conduct & Zero-Tolerance CSAM Policy

You agree not to use UwUChat or Capsize infrastructure to generate, solicit, or distribute child sexual abuse material (CSAM/CSAE), harass or threaten real people, publish non-consensual intimate imagery, or disrupt Capsize services. Confirmed CSAM/CSAE incidents are permanently banned and reported to NCMEC and law enforcement under 18 U.S.C. § 2258A. See [Child Safety Standards](/child-safety).

---

## 5. Licensing & Trademarks

Native UwUChat Android and desktop builds are proprietary software owned by Capsize LLC unless a specific repository states an explicit open-source license (such as Apache-2.0 for designated open-source components). **UwUChat**, **Capsize**, and the Capsize wave logo remain trademarks of Capsize LLC.

---

## 6. Warranty Disclaimer, Liability & Governing Law

UwUChat and \`uwuchat.com\` are provided **"as is"** and **"as available"** without warranties of any kind to the fullest extent permitted by law. Capsize LLC's total aggregate liability for claims relating to UwUChat will not exceed the greater of (a) the amount you paid directly to Capsize LLC in the 12 months preceding the claim or (b) **$50 USD**.

These Terms are governed by the laws of the **State of Colorado**, excluding conflict-of-law rules. Except for small-claims court or injunctive relief in Denver, Colorado, disputes are resolved by binding individual arbitration under AAA Consumer Arbitration Rules (30-day opt-out via **contact@uwuchat.com**).

---

## 7. DMCA & Contact

**Designated DMCA Agent & Legal Contact:** Capsize LLC, Colorado, United States — **contact@uwuchat.com**
`;

export default function TermsOfService() {
  const { t, i18n } = useTranslation();
  const notice = t("legal.english_binding_notice");
  const showNotice = i18n.resolvedLanguage !== "en" && Boolean(notice);

  return (
    <PublicShell stickyFooter={false}>
      <div className={styles.page}>
        <article className={`${styles.card} ${styles.prose}`}>
          {showNotice && <div className={styles.infoBox}>{notice}</div>}
          <ReactMarkdown remarkPlugins={GFM_PLUGINS}>
            {TOS_CONTENT}
          </ReactMarkdown>
        </article>
      </div>
    </PublicShell>
  );
}
