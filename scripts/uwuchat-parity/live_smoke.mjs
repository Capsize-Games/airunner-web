#!/usr/bin/env node
/**
 * live_smoke.mjs -- run every matrix probe and write results.
 *
 * Offline-safe: unreachable endpoints become red rows with the real
 * error, never silent green. Reachability alone reports "not-run"
 * until UWUCHAT_PARITY_RUN_INFERENCE=1 executes bounded live probes.
 *
 * Env:
 *   UWUCHAT_PARITY_OPENROUTER_KEY   optional BYOK key for live rows
 *   UWUCHAT_PARITY_AIRUNNER_URL     default http://127.0.0.1:8080
 *   UWUCHAT_PARITY_AIRUNNER_TOKEN   optional token for local AIRunner
 *   UWUCHAT_PARITY_OLLAMA_URL       default http://127.0.0.1:11434
 *   UWUCHAT_PARITY_LOCALNODE_URL    default http://127.0.0.1:8188
 *   UWUCHAT_PARITY_SERVER_URL       unset => server rows are not-run
 *   UWUCHAT_PARITY_RUN_INFERENCE    "1" => run bounded generation probes
 *
 * Exit: 0 when no row fails, 1 when any row fails.
 */

import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { execSync } from "node:child_process";
import { ROW_DEFS, evaluateRows, renderMarkdown, summarize } from "./matrix.mjs";
import {
  probeArtModels,
  probeChatModels,
  probeDekUnlockRecovery,
  probeDeltaSync,
  probeLocalNode,
  probeOllamaTags,
  probeVoiceModels,
  repoRoot,
  staticExportMerge,
  staticMemory,
  staticNotApplicable,
  staticReasoning,
  staticTools,
  staticVoiceClient,
} from "./probes.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const root = repoRoot(here);

function env(name, fallback) {
  const v = (process.env[name] || "").trim();
  return v || fallback;
}

function commitSha() {
  try {
    return execSync("git rev-parse --short HEAD", { cwd: root }).toString().trim();
  } catch {
    return "unknown";
  }
}

/**
 * Airunner vision status. Loaded dynamically so the smoke run degrades
 * to the documented fail row (identical status and detail) instead of
 * crashing when the probes module it runs against predates the export.
 */
async function loadVisionNote() {
  const fallback = {
    status: "fail",
    detail: "unsupported: airunner legacy_openai_compat stringifies content (upstream multimodal gap per arch doc)",
  };
  try {
    const probes = await import("./probes.mjs");
    if (typeof probes.staticVisionAirrunner === "function") return probes.staticVisionAirrunner();
  } catch {
    // Fall through to the fallback below.
  }
  return fallback;
}

async function collect() {
  const airunner = env("UWUCHAT_PARITY_AIRUNNER_URL", "http://127.0.0.1:8080");
  const airunnerToken = env("UWUCHAT_PARITY_AIRUNNER_TOKEN", "");
  const ollama = env("UWUCHAT_PARITY_OLLAMA_URL", "http://127.0.0.1:11434");
  const localnode = env("UWUCHAT_PARITY_LOCALNODE_URL", "http://127.0.0.1:8188");
  const serverUrl = env("UWUCHAT_PARITY_SERVER_URL", "");
  const orKey = env("UWUCHAT_PARITY_OPENROUTER_KEY", "");
  const runInference = env("UWUCHAT_PARITY_RUN_INFERENCE", "") === "1";
  const orModel = env("UWUCHAT_PARITY_OPENROUTER_MODEL", "");
  const airModel = env("UWUCHAT_PARITY_AIRUNNER_MODEL", "");
  const olModel = env("UWUCHAT_PARITY_OLLAMA_MODEL", "");
  const airHeaders = airunnerToken
    ? { Authorization: "Bearer " + airunnerToken, "X-AIRunner-Token": airunnerToken }
    : {};
  const outcomes = [];

  if (orKey) {
    const r = await probeChatModels(
      "openrouter",
      "https://openrouter.ai/api/v1",
      { Authorization: "Bearer " + orKey },
      { runInference, model: orModel },
    );
    outcomes.push({ key: "send-stream/openrouter", ...r });
    outcomes.push({
      key: "attachment-vision/openrouter",
      status: "not-run",
      detail: "needs a live vision-model run even when chat passes",
    });
  } else {
    outcomes.push({
      key: "send-stream/openrouter",
      status: "not-run",
      detail: "no BYOK key (set UWUCHAT_PARITY_OPENROUTER_KEY)",
    });
    outcomes.push({
      key: "attachment-vision/openrouter",
      status: "not-run",
      detail: "no BYOK key (set UWUCHAT_PARITY_OPENROUTER_KEY)",
    });
  }

  const air = await probeChatModels("airunner", airunner + "/v1", airHeaders, {
    runInference,
    model: airModel,
  });
  outcomes.push({ key: "send-stream/airunner", ...air });
  outcomes.push({
    key: "image-generate/airunner",
    ...(await probeArtModels(airunner, { runInference, headers: airHeaders })),
  });
  outcomes.push({
    key: "voice-roundtrip/airunner",
    ...(await probeVoiceModels(airunner, { runInference, headers: airHeaders })),
  });
  outcomes.push({ key: "attachment-vision/airunner", ...(await loadVisionNote()) });

  const ol = await probeOllamaTags(ollama, { runInference, model: olModel });
  outcomes.push({ key: "send-stream/ollama", ...ol });
  outcomes.push({
    key: "attachment-vision/ollama",
    ...(ol.status === "pass"
      ? staticNotApplicable("needs a live vision-model run even when ollama is up")
      : ol.status === "not-run"
        ? staticNotApplicable("needs a live vision-model run")
        : { status: "not-run", detail: "ollama down (" + ol.detail + ")" }),
  });

  const voiceClient = staticVoiceClient(root);
  const voiceFallbackNote =
    voiceClient.status === "fail" ? "browser fallback unbuilt (lands with #19)" : "browser fallback needs a mic run";

  outcomes.push({ key: "image-generate/openrouter", ...staticNotApplicable("openrouter has no /api/v1/art route; local-only") });
  outcomes.push({ key: "image-generate/ollama", ...staticNotApplicable("ollama has no art route; local-only") });
  outcomes.push({ key: "voice-roundtrip/openrouter", ...staticNotApplicable("no voice route on openrouter; " + voiceFallbackNote) });
  outcomes.push({ key: "voice-roundtrip/ollama", ...staticNotApplicable("no voice route on ollama; " + voiceFallbackNote) });

  for (const p of ["openrouter", "airunner", "ollama"]) {
    outcomes.push({ key: "reasoning-trace/" + p, ...staticReasoning(root) });
    outcomes.push({ key: "memory-recall/" + p, ...staticMemory(root) });
    outcomes.push({ key: "tool-search/" + p, ...staticTools(root) });
  }

  outcomes.push({ key: "export-import-merge/client", ...staticExportMerge(root) });
  outcomes.push({ key: "node-pairing/localnode", ...(await probeLocalNode(localnode)) });
  outcomes.push({ key: "delta-sync/server", ...(await probeDeltaSync(serverUrl)) });
  outcomes.push({
    key: "dek-unlock-recovery/server",
    ...(await probeDekUnlockRecovery(serverUrl)),
  });
  return outcomes;
}

function definedKeys() {
  return new Set(ROW_DEFS.map((d) => d.key));
}

async function main() {
  const outcomes = await collect();
  const wanted = definedKeys();
  const missing = [...wanted].filter((k) => !outcomes.some((o) => o.key === k));
  for (const k of missing) outcomes.push({ key: k, status: "not-run", detail: "probe not implemented yet" });
  const rows = evaluateRows(outcomes);
  const meta = { commit: commitSha(), stamp: new Date().toISOString() };
  const outDir = join(here, "results");
  mkdirSync(outDir, { recursive: true });
  writeFileSync(join(outDir, "latest.json"), JSON.stringify({ meta, rows }, null, 2) + "\n");
  writeFileSync(join(outDir, "MATRIX.md"), renderMarkdown(rows, meta) + "\n");
  const counts = summarize(rows);
  console.log("matrix: " + counts.pass + " pass, " + counts.fail + " fail, " + counts["not-run"] + " not-run");
  process.exit(counts.fail > 0 ? 1 : 0);
}

await main();
