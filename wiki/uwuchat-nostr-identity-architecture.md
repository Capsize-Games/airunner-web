# UwUChat — Nostr & Capsize Identity Integration Architecture

## Purpose

This document defines how **Capsize Identity** (`capsize-identity` OIDC) and **Nostr** (NIP-07 browser signers, NIP-98 HTTP auth proofs, NIP-01 relays, and `capsize-social`) tie into UwUChat across browser `/chat`, Local Node, and hosted deployments without weakening UwUChat's zero-account or local-first privacy guarantees.

## Core Principles

1. **Zero-account `/chat` stays zero-account.**
   - `uwuchat.com/chat` works immediately with no login, no Capsize Identity session, and no Nostr key.
   - Capsize Identity and Nostr are strictly opt-in controls inside Settings / Identity.
2. **Identity login is separate from encryption keys (`CLIENT_KEYS_CONTRACT.md`).**
   - Capsize Identity (whether authenticated by password or by Nostr NIP-07/NIP-98) proves *who* is signing in.
   - Chat DEK wrapping/unwrapping stays controlled by the user's separate unlock secret (A3 client-keys envelope on Local Node or encrypted Sync v2 passphrase in browser mode). Never derive or replace a DEK from a Nostr key or OIDC token.
3. **Zero server custody of Nostr private keys.**
   - Private keys stay exclusively inside a NIP-07 browser extension (`window.nostr`) or the user's local device keyring.
   - UwUChat servers, `capsize-identity`, and `capsize-social` only ever see public keys (`pubkey` / `npub`) and signed events/proofs.
4. **No relay dependency for login and no private chats on relays.**
   - Nostr OIDC sign-in inside `capsize-identity` uses direct same-origin NIP-98 challenges — login never depends on public Nostr relay availability.
   - Nostr publishing is limited to explicit, user-authored public notes or explicitly shared public character profiles. Private messages, prompts, and memories never leave the local workspace for relays.
   - BitChat is never used as an authentication or login mechanism.

## Integration Layers

### Layer 1: Capsize Identity OIDC (`capsize-identity` ↔ UwUChat)
- **Protocol:** Authorization Code + PKCE (`S256`, public clients `uwuchat-web` and `uwuchat-desktop`).
- **UwUChat client:** `projects/uwuchat/client/auth/capsizeOidc.ts` + `capsizeIdToken.ts` + `CapsizeCallbackPage.tsx`.
- **UwUChat server:** `projects/uwuchat_hosted/server/capsize_identity/routes.py` (`/api/v1/auth/capsize/{config,identity/status,link,login,unlock}`).
- **Settings wiring:**
  - Authenticated / hosted Settings modal exposes `CapsizeIdentityPanel` (link/unlink Capsize Identity) and Local Node A3 client-keys controls (`/api/v1/auth/capsize/client-keys/{status,migrate,rewrap,recover}`) under an **Account & Identity** tab.
  - Browser `/chat` Settings exposes an opt-in **Identity & Nostr** tab where users can connect to a configured Capsize Identity / Local Node endpoint via PKCE without gating chat behind login.
- **Nostr login comes for free via OIDC:**
  - When `capsize-identity` enables `CAPSIZE_OIDC_NOSTR_ENABLED=true` (`routes_oidc_nostr.py` + `routes_nostr_link.py`), the Identity login page runs NIP-07 + NIP-98 verification and completes the normal OIDC PKCE callback. UwUChat receives standard RS256 OIDC tokens with zero custom Nostr auth verification inside UwUChat.

### Layer 2: Browser-Local Nostr Identity & Relay Client (`/chat` & Local Node)
- **Modules (`projects/uwuchat/client/local_workspace/`):**
  - `nostrBech32.ts`: Pure TypeScript Bech32 encoder/decoder for `npub1...` ↔ 64-char hex secp256k1 pubkeys (zero external dependencies, Safari 15 safe).
  - `nostrIdentity.ts`: NIP-07 (`window.nostr`) detection, pubkey connection, read-only `npub` import, NIP-98 (`kind: 27235`) signed `Authorization: Nostr <base64>` proof builder (SHA-256 payload tag via WebCrypto), and signed `kind: 1` note builder.
  - `nostrRelay.ts`: Validated relay URL management (`wss://` or loopback `ws://127.0.0.1`/`localhost`), direct NIP-01 WebSocket `EVENT` publish and `REQ`/`EVENT`/`EOSE` chronological feed fetch with timeouts and strict event shape checks.
  - `nostrSocialClient.ts`: Typed client for `capsize-social` `/api/social/nostr-link` (`POST`/`GET`/`DELETE` with OIDC Bearer + `X-Nostr-Proof` NIP-98 header) and `/api/nostr-relay/{publish,feed}`.
- **Storage:** Public identity metadata (`pubkey`, `npub`, mode `"nip07" | "readonly"`, relay URLs, optional `capsize-social` origin) stored in browser `localStorage`; never stores `nsec` private keys.
- **Hosted profile links:** `projects/uwuchat/client/data/socialLinks.ts` supports `nostr` (`npub1...`) profiles.

### Layer 3: Cross-Repo Capsize Service Prerequisites (Production Rollout)
To enable **Sign in with Nostr** on production `https://wxrq.org`:
1. Merge/publish `capsize-auth[nostr]` (`feature/nostr-auth-20261024`) to `main` so remote builds resolve `uv sync --locked`.
2. Rebase `capsize-platform-identity` Nostr OIDC routes (`routes_oidc_nostr.py`, `routes_nostr_link.py`) onto `capsize-platform` `issue-29/split-identity-files`, preserving `nostr_script_path` on failed password login retries and replacing `Base.metadata.create_all` with versioned migrations after confirming live Hetzner DB state.
3. Follow up with passwordless Nostr enrollment, key rotation, second-signer recovery, and pairwise OIDC subjects when moving beyond link-to-existing-account sign-in.
