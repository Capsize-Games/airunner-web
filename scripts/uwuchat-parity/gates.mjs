/**
 * gates.mjs -- cross-cutting parity gates (issue #25).
 *
 * Pure evaluators over injected file listings / locale objects so
 * Vitest covers pass + violation paths without touching the repo.
 * No regex lookbehind literals are used here (Safari 15 build rule).
 */

export const EGRESS_ALLOWLIST = [
  "127.0.0.1",
  "bsky.social",
  "iasp.info",
  "localhost",
  "ollama.com",
  "openrouter.ai",
  "uwuchat.com",
  "www.iasp.info",
];

export const EGRESS_PATH_ALLOWLIST = {
  "github.com": ["/capsize-games"],
};

export function hostOf(url) {
  const m = /^https?:\/\/([^/:?\s]+)/i.exec(url.trim());
  return m ? m[1].toLowerCase() : "";
}

export function pathOf(url) {
  const m = /^https?:\/\/[^/?#\s]+(\/[^?#\s]*)?/i.exec(url.trim());
  return m && m[1] ? m[1].toLowerCase() : "";
}

function isAllowedHostPath(host, path) {
  if (EGRESS_ALLOWLIST.includes(host)) return true;
  if (!Object.prototype.hasOwnProperty.call(EGRESS_PATH_ALLOWLIST, host)) {
    return false;
  }
  const prefixes = EGRESS_PATH_ALLOWLIST[host];
  return prefixes.some((pre) => path === pre || path.startsWith(pre + "/"));
}

/**
 * Fail when a runtime URL host (or host+path scope) is outside the
 * inventory. Tokens without a single alphanumeric (doc-text fragments
 * such as the bare "." in "http:// or https://") are not destinations
 * and are ignored. Subdomains need their own explicit entry: a parent
 * domain never covers its children.
 */
export function evaluateEgress(urls) {
  const violations = [];
  const seenHosts = new Set();
  const seenViolations = new Set();
  for (const url of urls) {
    const host = hostOf(url);
    if (!host || !/[a-z0-9]/i.test(host)) continue;
    seenHosts.add(host);
    const path = pathOf(url);
    if (!isAllowedHostPath(host, path)) {
      const label = Object.prototype.hasOwnProperty.call(EGRESS_PATH_ALLOWLIST, host)
        ? host + (path || "/")
        : host;
      if (!seenViolations.has(label)) {
        seenViolations.add(label);
        violations.push(label);
      }
    }
  }
  return {
    name: "egress-inventory",
    status: violations.length === 0 ? "pass" : "fail",
    detail:
      violations.length === 0
        ? "all " + seenHosts.size + " host(s) inventoried"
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
    if (Array.isArray(cur)) {
      return cur.length === 0 || cur.some((item) => typeof item === "string" && item.trim() === "");
    }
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

const POS_LOOKBEHIND_TOKEN = "(" + "?<=";
const NEG_LOOKBEHIND_TOKEN = "(" + "?<!";
const REGEXP_CTOR_PROBE_RE = /new\s+RegExp\s*\(\s*(["'`])(?:\\.|(?!\1).)*\1/g;

/** True when source contains a raw regex lookbehind literal (ignores runtime `new RegExp("...")` probes and comments). */
export function hasLookbehind(source) {
  const code = stripComments(source).replace(REGEXP_CTOR_PROBE_RE, "new RegExp()");
  return code.includes(POS_LOOKBEHIND_TOKEN) || code.includes(NEG_LOOKBEHIND_TOKEN);
}

/** Strip JS/TS line and block comments without touching string literals. */
export function stripComments(source) {
  let out = "";
  let state = "code";
  for (let i = 0; i < source.length; i += 1) {
    const ch = source[i];
    const next = source[i + 1];
    if (state === "code") {
      if (ch === "'" || ch === '"' || ch === "`") {
        state = ch;
        out += ch;
      } else if (ch === "/" && next === "/") {
        state = "line";
        out += " ";
        i += 1;
      } else if (ch === "/" && next === "*") {
        state = "block";
        out += " ";
        i += 1;
      } else {
        out += ch;
      }
    } else if (state === "line") {
      if (ch === "\n") {
        state = "code";
        out += "\n";
      }
    } else if (state === "block") {
      if (ch === "*" && next === "/") {
        state = "code";
        i += 1;
      } else if (ch === "\n") {
        out += "\n";
      }
    } else {
      out += ch;
      if (ch === "\\" && i + 1 < source.length) {
        out += next;
        i += 1;
      } else if (ch === state) {
        state = "code";
      }
    }
  }
  return out;
}
