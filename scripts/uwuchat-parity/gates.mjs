/**
 * gates.mjs -- cross-cutting parity gates (issue #25).
 *
 * Pure evaluators over injected file listings / locale objects so
 * Vitest covers pass + violation paths without touching the repo.
 * No regex lookbehind is used here (Safari 15 build rule).
 */

export const EGRESS_ALLOWLIST = [
  "127.0.0.1",
  "github.com",
  "iasp.info",
  "localhost",
  "openrouter.ai",
  "uwuchat.com",
  "www.iasp.info",
];

export function hostOf(url) {
  const m = /^https?:\/\/([^/:?\s]+)/i.exec(url.trim());
  return m ? m[1].toLowerCase() : "";
}

/**
 * Fail when a runtime URL host is outside the inventory. Tokens
 * without a single alphanumeric (doc-text fragments such as the
 * bare "." in "http:// or https://") are not destinations and are
 * ignored. Subdomains need their own explicit entry: a parent
 * domain never covers its children.
 */
export function evaluateEgress(urls) {
  const violations = [];
  const seen = new Set();
  for (const url of urls) {
    const host = hostOf(url);
    if (!host || !/[a-z0-9]/i.test(host) || seen.has(host)) continue;
    seen.add(host);
    if (!EGRESS_ALLOWLIST.includes(host)) violations.push(host);
  }
  return {
    name: "egress-inventory",
    status: violations.length === 0 ? "pass" : "fail",
    detail:
      violations.length === 0
        ? "all " + seen.size + " host(s) inventoried"
        : "uninventoried host(s): " + violations.join(", "),
  };
}

/** Every dotted leaf in `required` must exist non-empty in the locale. */
export function evaluateLocale(localeName, localeObj, required) {
  const missing = required.filter((key) => {
    const parts = key.split(".");
    let cur = localeObj;
    for (const part of parts) {
      if (cur === null || typeof cur !== "object" || !(part in cur)) return true;
      cur = cur[part];
    }
    if (typeof cur === "string") return cur.trim() === "";
    return cur === undefined || cur === null;
  });
  return {
    name: "i18n-" + localeName,
    status: missing.length === 0 ? "pass" : "fail",
    detail:
      missing.length === 0
        ? required.length + " key(s) present"
        : "missing/empty: " + missing.slice(0, 8).join(", ") + (missing.length > 8 ? "..." : ""),
  };
}

/** Collect dotted leaf paths (string/array leaves included). */
export function collectLeafKeys(obj, prefix) {
  const out = [];
  const base = prefix || "";
  for (const [key, value] of Object.entries(obj)) {
    const full = base ? base + "." + key : key;
    if (value !== null && typeof value === "object" && !Array.isArray(value)) {
      out.push(full);
      out.push(...collectLeafKeys(value, full));
    } else {
      out.push(full);
    }
  }
  return out;
}

/** Safari 15: build target pinned and no lookbehind literals. */
export function evaluateSafari(configs, sourcesWithLookbehind) {
  const bad = configs.filter((c) => !c.hasSafariTarget).map((c) => c.name);
  const notes = [];
  if (bad.length > 0) notes.push("missing safari target: " + bad.join(", "));
  if (sourcesWithLookbehind.length > 0) {
    notes.push("lookbehind in: " + sourcesWithLookbehind.slice(0, 5).join(", "));
  }
  return {
    name: "safari15-build",
    status: notes.length === 0 ? "pass" : "fail",
    detail: notes.length === 0 ? "safari15 target pinned, no lookbehind" : notes.join("; "),
  };
}

/** True when the source contains a (?<= or (?<! literal. */
export function hasLookbehind(source) {
  return source.includes("(?<=") || source.includes("(?<!");
}
