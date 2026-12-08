# Desktop Awareness — Consent-First Design (issue #28)

Date: 2026-12-08. Status: design only, gated. Owner go/no-go pending.
No implementation issue may be filed until the owner approves this
design. **No code in this spike observes the desktop, microphone,
or other apps.** This document names every data flow; any flow
not named here is out of scope and must not be built.

Related: [essential-features architecture](uwuchat-essential-features-architecture.md)
(privacy by partition, two local services),
[roadmap](uwuchat-roadmap.md) (awareness is planned, not shipped).

## 1. Defaults

- Awareness ships **disabled** and stays disabled until the user
  opts in per context type (see §3). A fresh install, a new UwU,
  and every upgrade default to off. There is no silent migration
  that turns observation on.
- Opt-in is per UwU, per device. Enabling awareness for one UwU
  never enables it for another; enabling it in the desktop
  companion never enables it in the browser.
- The companion shows a persistent visible awareness state
  (idle / observing / paused / muted / quiet-hours / disabled).
  Observation without a visible indicator is a defect.
- Pause, mute, quiet-hours, and immediate-disable controls sit
  next to the indicator. Disable stops collection synchronously
  and reports what was retained (see §5).

## 2. Non-goals (explicitly not authorized)

- No screen recording, no continuous video capture, no keylogging.
- No reading other apps' contents beyond the allowlist (§3).
- No microphone listening beyond explicit voice interaction the
  user started (existing STT path, unchanged by this design).
- No external sending of desktop context. Cloud remains optional
  and follows the existing provider-choice disclosure; desktop
  context never becomes a new cloud pipeline without a separate
  owner decision.
- Observation never implies permission to execute tools or act
  in another application.

## 3. Capture types and their consent gates

Each row is an independent gate. Enabling one never enables
another. Screenshots and accessibility text are evaluated
separately with their own consent surfaces — they are not
covered by the app/window-event gate.

| Context type | Default | Consent surface | Storage | Retention | Disable path |
|---|---|---|---|---|---|
| App/window focus events (app name, window title of allowlisted apps) | Off | Per-UwU toggle + allowlist picker | Local Node SQLite (device only) | 7 days, rolling | Toggle off purges this type |
| Sensitive-app exclusions (banking, password managers, health) | Excluded always | Built-in denylist, user-editable, never allowlistable | N/A (never collected) | N/A | N/A |
| Screenshots of allowlisted windows | Off | Separate explicit gate + per-capture indicator | Local Node only, encrypted at rest | 24 hours, rolling | Toggle off purges this type |
| Accessibility-tree text of allowlisted windows | Off | Separate explicit gate | Local Node only | 24 hours, rolling | Toggle off purges this type |
| Microphone for ambient awareness | Never | No gate is offered; only user-initiated voice | N/A | N/A | N/A |
| Idle/active timing (no content) | Off | Bundled with the focus-events gate | Local Node only | 7 days, rolling | Same toggle as focus events |

Rules:

- Explicit window events come first. Screenshots or
  accessibility evaluation each need their own gate and must
  never be implied by the focus-events gate.
- No continuous video by default, and no gate in this design
  authorizes it. A future video proposal needs a new design.
- Sensitive-app exclusions cannot be overridden by the
  allowlist. A banking window title is never collected even if
  the user allowlists the browser; the exclusion wins and the
  UI says so at the allowlist picker.
- Local-vs-external inference is disclosed per context type in
  Provider Setup: focus events are processed by the model the
  user already selected for dialogue; no new egress appears
  without updating the network egress inventory (per
  `projects/uwuchat/LOCAL_ARCHITECTURE.md`).

## 4. Proactive behavior rules

When awareness is on and a permitted context event arrives:

1. UwU may react with an expression change, a word balloon,
   and optional speech — in that order of intrusiveness, and
   speech only if the user enabled voice output.
2. Rate limits: at most one proactive balloon per 15 minutes
   per UwU; quiet hours suppress all proactive output except
   a user-configured allowlist of urgent triggers (none by
   default). Any user input resets the clock and takes
   precedence over a queued proactive message.
3. Interruption rules: a proactive balloon never steals focus,
   never produces sound when muted, and is dismissed by any
   click outside it. A second trigger while a balloon is open
   is queued, not stacked.
4. Clicking the balloon opens the existing chat (no new
   composer surface) with the desktop source and room
   provenance recorded on the exchange: which app/window
   triggered it and which room it landed in.
5. Every proactive message carries its trigger in an
   inspectable "why this appeared" affordance. A proactive
   message the user cannot trace to a retained context item
   is a defect.

## 5. Retention, inspection, deletion

- The user can inspect exactly what context was retained: a
  per-UwU awareness log (timestamp, context type, source
  app/window, retained summary) rendered from Local Node data.
- Retention windows and storage location are named per data
  type in §3. Nothing is kept longer, elsewhere, or in
  another format.
- Deletion: per-item delete, per-type purge, and 1-click wipe
  of all awareness data. Wipe follows the existing
  `DataRequest.tsx` pattern (async IDB-aware clear plus
  `indexedDB.deleteDatabase` semantics on the browser side;
  Local Node table truncation server-side) and preserves the
  post-wipe zero-footprint invariant.
- Export (Data Request) includes awareness data when present,
  clearly labeled by context type, or states that none exists.

## 6. Threat and privacy checklist

- [ ] Focus events cannot leak passwords: window titles of
      excluded apps are filtered before storage, not after.
- [ ] Screenshots never include excluded-app windows, even
      during alt-tab transitions (capture on settled focus,
      not on focus-change edge).
- [ ] Accessibility text is never collected for permission
      prompts, installers, or password fields.
- [ ] The awareness log itself reveals no more than the
      retained items (no previews beyond what is stored).
- [ ] Multi-user machines: awareness data is per OS user and
      per UwU; switching OS users never exposes the log.
- [ ] Backup/restore and portable sync exclude awareness
      data by default; including it needs explicit choice.
- [ ] Telemetry: awareness on/off state is never reported
      anywhere. No new network egress.
- [ ] i18n: every future user-visible string from this design
      ships in all 7 UI locales (`en`, `de`, `es`, `id`,
      `ja`, `ko`, `pt`) with no hardcoded English copy.
- [ ] Client compatibility: any future UI keeps the
      `safari15` build target (no regex lookbehind) and the
      Safari-safe UUID helper.

## 7. Owner decisions required before any implementation

1. Approve or amend the per-type defaults and retention
   windows in §3.
2. Approve the built-in sensitive-app denylist contents and
   whether users may remove (not just add) entries.
3. Approve the 15-minute rate limit and quiet-hours defaults.
4. Decide whether screenshots gate ships at all (the design
   supports "focus events only" as the whole feature).
5. Record the go/no-go in `wiki/uwuchat-roadmap.md`; only a
   "go" may spawn implementation issues, one per gate.
