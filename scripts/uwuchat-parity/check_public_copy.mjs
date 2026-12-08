#!/usr/bin/env node
/**
 * check_public_copy.mjs -- verify landing/settings copy against the
 * latest matrix output. Exits 1 on any unverified claim or when no
 * matrix output exists yet.
 */

import { existsSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { CLAIMS, evaluateClaims } from "./copycheck.mjs";
import { repoRoot } from "./probes.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const root = repoRoot(here);

function main() {
  const latest = join(here, "results", "latest.json");
  if (!existsSync(latest)) {
    console.log("FAIL public-copy: no matrix output yet (run live_smoke.mjs first)");
    process.exit(1);
  }
  const data = JSON.parse(readFileSync(latest, "utf8"));
  const statusByKey = {};
  for (const row of data.rows) statusByKey[row.key] = row.status;
  const gatesPath = join(here, "results", "gates.json");
  if (existsSync(gatesPath)) {
    const gates = JSON.parse(readFileSync(gatesPath, "utf8"));
    for (const g of gates.results) statusByKey[g.name] = g.status;
  }
  const { unknown, violations } = evaluateClaims(CLAIMS, statusByKey);
  if (unknown.length > 0) {
    for (const u of unknown) console.log("ERROR claim wiring: " + u);
    process.exit(1);
  }
  if (violations.length > 0) {
    for (const v of violations) console.log("FAIL claim: " + v);
    console.log("public-copy: unverified claims present");
    process.exit(1);
  }
  console.log("PASS public-copy: every claim has a passing row");
}

main();
