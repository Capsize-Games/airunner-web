/**
 * probes.mjs -- evidence collectors for the parity matrix.
 *
 * Live probes use fetch with a short timeout and record the real
 * error (ECONNREFUSED, HTTP status, ...) so a stopped backend turns
 * exactly its rows red instead of passing vacuously. Static probes
 * read repo source as evidence for capabilities that are present or
 * absent in this checkout.
 */

import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";

export const TIMEOUT_MS = 4000;

export function repoRoot(scriptDir) {
  return join(scriptDir, "..", "..");
}

async function getJson(url, headers) {
  const res = await fetch(url, {
    headers,
    signal: AbortSignal.timeout(TIMEOUT_MS),
  });
  if (!res.ok) {
    const err = new Error("HTTP " + res.status);
    err.httpStatus = res.status;
    throw err;
  }
  return res.json();
}

function connFail(label, err) {
  const cause = err && err.cause ? String(err.cause) : "";
  const msg = cause || (err && err.message ? err.message : String(err));
  return { status: "fail", detail: (label + " unreachable: " + msg).slice(0, 220) };
}

export async function probeChatModels(name, baseUrl, headers) {
  try {
    const json = await getJson(baseUrl + "/models", headers || {});
    const n = Array.isArray(json.data) ? json.data.length : 0;
    return { status: "pass", detail: name + " lists " + n + " model(s)" };
  } catch (err) {
    return connFail(name, err);
  }
}

export async function probeArtModels(origin) {
  try {
    const json = await getJson(origin + "/api/v1/art/models");
    const n = Array.isArray(json.models) ? json.models.length : 0;
    return { status: "pass", detail: "art models reachable (" + n + " listed)" };
  } catch (err) {
    return connFail("art endpoint", err);
  }
}

export async function probeVoiceModels(origin) {
  for (const kind of ["stt", "tts"]) {
    try {
      await getJson(origin + "/api/v1/" + kind + "/models");
    } catch (err) {
      const cause = err && err.cause ? String(err.cause) : err.message;
      return { status: "fail", detail: (kind + " models unreachable: " + cause).slice(0, 220) };
    }
  }
  return { status: "pass", detail: "endpoints reachable (stt, tts); full round-trip needs a browser mic run" };
}

export async function probeOllamaTags(origin) {
  try {
    const json = await getJson(origin + "/api/tags");
    const n = Array.isArray(json.models) ? json.models.length : 0;
    return { status: "pass", detail: "ollama serves " + n + " local model(s)" };
  } catch (err) {
    return connFail("ollama", err);
  }
}

export async function probeLocalNode(baseUrl) {
  try {
    await getJson(baseUrl + "/api/v1/auth/capabilities");
    return { status: "pass", detail: "local node capabilities reachable" };
  } catch (err) {
    return connFail("local node", err);
  }
}

function hasNeedle(root, relFiles, needles) {
  const hits = [];
  for (const rel of relFiles) {
    const full = join(root, rel);
    if (!existsSync(full)) continue;
    const text = readFileSync(full, "utf8");
    for (const needle of needles) {
      if (text.includes(needle)) hits.push(rel + " contains " + needle);
    }
  }
  return hits;
}

const LW = "projects/uwuchat/client/local_workspace";

export function staticReasoning(root) {
  const hits = hasNeedle(root, [LW + "/directChatClient.ts"], ["reasoning_content", "<think"]);
  if (hits.length > 0) {
    return { status: "not-run", detail: "parser present (" + hits[0] + "); needs a live reasoning-model run" };
  }
  return { status: "fail", detail: "no reasoning_content/<think> parsing in base client (lands with #29)" };
}

export function staticMemory(root) {
  const missing = [LW + "/idb.ts", LW + "/memory.ts"].filter((f) => !existsSync(join(root, f)));
  if (missing.length === 0) {
    return { status: "not-run", detail: "IDB memory store present; recall across reload needs a browser run" };
  }
  return { status: "fail", detail: "missing " + missing.join(", ") + " (lands with #15/#17)" };
}

export function staticTools(root) {
  const missing = [LW + "/tools.ts", LW + "/toolBroker.ts"].filter((f) => !existsSync(join(root, f)));
  if (missing.length === 0) {
    return { status: "not-run", detail: "tool broker present; live search call needs a browser run" };
  }
  return { status: "fail", detail: "missing " + missing.join(", ") + " (lands with #21)" };
}

export function staticVoiceClient(root) {
  if (existsSync(join(root, LW + "/voice.ts"))) {
    return { status: "not-run", detail: "voice contract present; round-trip needs a browser mic run" };
  }
  return { status: "fail", detail: "missing voice.ts contract (lands with #19)" };
}

export function staticVisionAirunner() {
  return {
    status: "fail",
    detail: "unsupported: airunner legacy_openai_compat stringifies content (upstream multimodal gap per arch doc)",
  };
}

export function staticNotApplicable(reason) {
  return { status: "not-run", detail: reason };
}

export function staticExportMerge(root) {
  const text = readFileSync(join(root, LW + "/storage.ts"), "utf8");
  if (text.includes("normalizeImportedWorkspace")) {
    return { status: "not-run", detail: "overwrite import exists; LWW merge needs a browser run (lands with #22)" };
  }
  return { status: "fail", detail: "no workspace import path in base client" };
}
