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
} from "./gates.mjs";
import { repoRoot } from "./probes.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const root = repoRoot(here);

const CHAT_DIRS = [
  "projects/uwuchat/client/local_workspace",
  "projects/uwuchat/client/components/localchat",
  "projects/uwuchat/client/components/landing",
  "projects/uwuchat/client/components/legal",
  "projects/uwuchat/client/hooks",
];

const URL_RE = /https?:\/\/[^/:?\s"'`]+/gi;

function listSources(dir) {
  const out = [];
  const full = join(root, dir);
  if (!existsSync(full)) return out;
  for (const entry of readdirSync(full, { withFileTypes: true })) {
    const rel = join(dir, entry.name);
    if (entry.isDirectory()) {
      if (entry.name === "node_modules") continue;
      out.push(...listSources(rel));
    } else if (/\.tsx?$/.test(entry.name) && !/\.test\.tsx?$/.test(entry.name)) {
      out.push(rel);
    }
  }
  return out;
}

function collectUrls() {
  const urls = [];
  for (const dir of CHAT_DIRS) {
    for (const rel of listSources(dir)) {
      const text = readFileSync(join(root, rel), "utf8");
      const hits = text.match(URL_RE) || [];
      for (const h of hits) {
        if (h.startsWith("http://127.0.0.1")) {
          urls.push("http://127.0.0.1");
        } else {
          urls.push(h);
        }
      }
    }
  }
  return urls;
}

function findLookbehind() {
  const bad = [];
  for (const dir of CHAT_DIRS) {
    for (const rel of listSources(dir)) {
      if (hasLookbehind(readFileSync(join(root, rel), "utf8"))) bad.push(rel);
    }
  }
  return bad;
}

function readViteTarget(rel) {
  const full = join(root, rel);
  if (!existsSync(full)) return { name: rel, hasSafariTarget: false };
  const text = readFileSync(full, "utf8");
  return { name: rel, hasSafariTarget: text.includes("safari15") };
}

function scopedKeys(source, wantedPrefixes) {
  return collectLeafKeys(source).filter((k) => wantedPrefixes.some((p) => k === p || k.startsWith(p + ".")));
}

function main() {
  const locales = ["en", "de", "es", "id", "ja", "ko", "pt"];
  const source = JSON.parse(readFileSync(join(root, "projects/uwuchat/client/i18n/en.json"), "utf8"));
  const required = scopedKeys(source, ["localChat", "landingV2", "dataRequest"]);
  const results = [evaluateEgress(collectUrls())];
  for (const loc of locales) {
    const obj = JSON.parse(readFileSync(join(root, "projects/uwuchat/client/i18n/" + loc + ".json"), "utf8"));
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
