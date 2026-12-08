#!/usr/bin/env node
/**
 * check_gates.mjs -- run the cross-cutting gates against this checkout.
 * Exit 0 when every gate passes, 1 otherwise.
 */

import { existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  collectLeafKeys,
  evaluateEgress,
  evaluateLocale,
  evaluateSafari,
  hasLookbehind,
  stripComments,
} from "./gates.mjs";
import { repoRoot } from "./probes.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const root = repoRoot(here);

const UWUCHAT_CLIENT_DIR = "projects/uwuchat/client";
const URL_RE = /https?:\/\/[^\s"'`<>()]+/gi;
const XML_NS_PREFIXES = ["http://www.w3.org/"];
// Static user-profile social link template catalog (display links with {} placeholders, not network egress).
const EGRESS_EXEMPT_FILES = new Set(["projects/uwuchat/client/data/socialLinks.ts"]);

function listSources(dir) {
  const out = [];
  const full = join(root, dir);
  if (!existsSync(full)) return out;
  for (const entry of readdirSync(full, { withFileTypes: true })) {
    const rel = join(dir, entry.name);
    if (entry.isDirectory()) {
      if (entry.name === "node_modules" || entry.name === "dist" || entry.name === ".git") continue;
      out.push(...listSources(rel));
    } else if (/\.tsx?$/.test(entry.name) && !/\.test\.tsx?$/.test(entry.name)) {
      out.push(rel);
    }
  }
  return out;
}

function collectUrls() {
  const urls = [];
  for (const rel of listSources(UWUCHAT_CLIENT_DIR)) {
    if (EGRESS_EXEMPT_FILES.has(rel)) continue;
    const text = stripComments(readFileSync(join(root, rel), "utf8"));
    const hits = text.match(URL_RE) || [];
    for (const raw of hits) {
      const cleaned = raw.replace(/[.,;:]+$/, "");
      if (XML_NS_PREFIXES.some((prefix) => cleaned.toLowerCase().startsWith(prefix))) {
        continue;
      }
      urls.push(cleaned);
    }
  }
  return urls;
}

function findLookbehind() {
  const bad = [];
  for (const rel of listSources(UWUCHAT_CLIENT_DIR)) {
    if (hasLookbehind(readFileSync(join(root, rel), "utf8"))) bad.push(rel);
  }
  const gatesRel = "scripts/uwuchat-parity/gates.mjs";
  if (existsSync(join(root, gatesRel)) && hasLookbehind(readFileSync(join(root, gatesRel), "utf8"))) {
    bad.push(gatesRel);
  }
  return bad;
}

function readViteTarget(rel) {
  const full = join(root, rel);
  if (!existsSync(full)) return { name: rel, hasSafariTarget: false };
  const text = readFileSync(full, "utf8");
  return { name: rel, hasSafariTarget: text.includes("safari15") };
}

function main() {
  const locales = [
    "en",
    "de",
    "es",
    "id",
    "ja",
    "ko",
    "pt",
    "fr",
    "it",
    "nl",
    "ru",
    "zh",
    "ar",
    "hi",
    "tr",
    "pl",
  ];
  const source = JSON.parse(readFileSync(join(root, "projects/uwuchat/client/i18n/en.json"), "utf8"));
  const allKeys = collectLeafKeys(source);
  const results = [evaluateEgress(collectUrls())];
  for (const loc of locales) {
    const obj = JSON.parse(readFileSync(join(root, "projects/uwuchat/client/i18n/" + loc + ".json"), "utf8"));
    const required =
      loc === "en" ? allKeys.filter((k) => k !== "legal.english_binding_notice") : allKeys;
    results.push(evaluateLocale(loc, obj, required));
  }
  results.push(
    evaluateSafari(
      [readViteTarget("client/vite.config.ts"), readViteTarget("projects/uwuchat/client/vite.config.ts")],
      findLookbehind(),
    ),
  );
  const outDir = join(here, "results");
  mkdirSync(outDir, { recursive: true });
  writeFileSync(join(outDir, "gates.json"), JSON.stringify({ results }, null, 2) + "\n");
  let failed = 0;
  for (const r of results) {
    console.log((r.status === "pass" ? "PASS" : "FAIL") + " " + r.name + ": " + r.detail);
    if (r.status !== "pass") failed += 1;
  }
  process.exit(failed > 0 ? 1 : 0);
}

main();
