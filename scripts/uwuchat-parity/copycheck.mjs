/**
 * copycheck.mjs -- public-copy-vs-matrix check (issue #25).
 *
 * Landing/settings copy may claim a capability for a provider only
 * when that capability's matrix row passes. Pure evaluator over
 * injected claims + row statuses so Vitest covers every outcome.
 */

export const CLAIMS = [
  { id: "browser-byok-chat", needs: ["send-stream/openrouter"] },
  { id: "browser-local-chat", needs: ["send-stream/airunner"] },
  { id: "offline-local", needs: ["send-stream/airunner"] },
  { id: "ollama-support", needs: ["send-stream/ollama"] },
  { id: "export-import-wipe", needs: ["export-import-merge/client"] },
  { id: "direct-no-proxy", needs: ["egress-inventory"] },
];

/**
 * Returns { violations, unknown }. A claim with a failing or
 * not-run row is a violation; a claim naming no known row is an
 * error in the check itself.
 */
export function evaluateClaims(claims, statusByKey) {
  const violations = [];
  const unknown = [];
  for (const claim of claims) {
    for (const need of claim.needs) {
      if (!Object.prototype.hasOwnProperty.call(statusByKey, need)) {
        unknown.push(claim.id + " needs unknown row " + need);
        continue;
      }
      const st = statusByKey[need];
      if (st !== "pass") violations.push(claim.id + ": " + need + " is " + st);
    }
  }
  return { unknown, violations };
}
