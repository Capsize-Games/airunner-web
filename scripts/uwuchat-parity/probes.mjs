/**
 * probes.mjs -- evidence collectors for the parity matrix.
 *
 * Live probes use fetch with a short timeout and record the real
 * error (ECONNREFUSED, HTTP status, ...) so a stopped backend turns
 * exactly its rows red instead of passing vacuously. Reachability
 * alone never marks send-stream, image-generate, voice-roundtrip,
 * delta-sync, or dek-unlock-recovery as pass.
 */

import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";

export const TIMEOUT_MS = 4000;
export const INFERENCE_TIMEOUT_MS = 15000;

export function repoRoot(scriptDir) {
  return join(scriptDir, "..", "..");
}

async function getJson(url, headers, timeoutMs) {
  const res = await fetch(url, {
    headers,
    signal: AbortSignal.timeout(timeoutMs || TIMEOUT_MS),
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

function failMsg(label, err) {
  const msg = err && err.message ? err.message : String(err);
  return { status: "fail", detail: (label + ": " + msg).slice(0, 220) };
}

async function readSseText(res) {
  const text = await res.text();
  let collected = "";
  for (const rawLine of text.split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line.startsWith("data:")) continue;
    const payload = line.slice(5).trim();
    if (!payload || payload === "[DONE]") continue;
    try {
      const parsed = JSON.parse(payload);
      const choice = parsed.choices && parsed.choices[0];
      const delta = (choice && (choice.delta || choice.message)) || {};
      if (typeof delta.content === "string") collected += delta.content;
      if (typeof delta.reasoning_content === "string") collected += delta.reasoning_content;
    } catch {
      // Ignore malformed SSE keepalive frames.
    }
  }
  return collected.trim();
}

async function readNdjsonText(res) {
  const text = await res.text();
  let collected = "";
  for (const rawLine of text.split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line) continue;
    try {
      const parsed = JSON.parse(line);
      const msg = parsed.message || {};
      if (typeof msg.content === "string") collected += msg.content;
      if (typeof msg.thinking === "string") collected += msg.thinking;
      if (typeof parsed.response === "string") collected += parsed.response;
    } catch {
      // Ignore non-JSON lines.
    }
  }
  return collected.trim();
}

export async function probeChatModels(name, baseUrl, headers, opts) {
  let json;
  try {
    json = await getJson(baseUrl + "/models", headers || {});
  } catch (err) {
    return connFail(name, err);
  }
  const models = Array.isArray(json.data) ? json.data : [];
  if (!opts || !opts.runInference) {
    return {
      status: "not-run",
      detail:
        "reachability only; set UWUCHAT_PARITY_RUN_INFERENCE=1 for live generation (" +
        models.length +
        " model(s) listed)",
    };
  }
  const firstId = models[0] && models[0].id ? String(models[0].id) : "";
  const model = (opts.model || firstId).trim();
  if (!model) {
    return {
      status: "not-run",
      detail: "reachable but 0 models listed; cannot run inference probe",
    };
  }
  try {
    const res = await fetch(baseUrl + "/chat/completions", {
      method: "POST",
      headers: { ...(headers || {}), "Content-Type": "application/json" },
      body: JSON.stringify({
        model,
        messages: [{ role: "user", content: "Reply with ok." }],
        max_tokens: 8,
        stream: true,
      }),
      signal: AbortSignal.timeout(INFERENCE_TIMEOUT_MS),
    });
    if (!res.ok) return failMsg(name + " stream failed", new Error("HTTP " + res.status));
    const reply = await readSseText(res);
    if (!reply) return { status: "fail", detail: name + " stream returned empty response" };
    return { status: "pass", detail: name + " streamed live response (" + model + ")" };
  } catch (err) {
    return failMsg(name + " stream failed", err);
  }
}

export async function probeArtModels(origin, opts) {
  const headers = (opts && opts.headers) || {};
  let json;
  try {
    json = await getJson(origin + "/api/v1/art/models", headers);
  } catch (err) {
    return connFail("art endpoint", err);
  }
  const models = Array.isArray(json.data)
    ? json.data
    : Array.isArray(json.models)
      ? json.models
      : [];
  if (!opts || !opts.runInference) {
    return {
      status: "not-run",
      detail:
        "reachability only; set UWUCHAT_PARITY_RUN_INFERENCE=1 for live generation (" +
        models.length +
        " art model(s) listed)",
    };
  }
  const firstId =
    models[0] && typeof models[0] === "object"
      ? String(models[0].id || "")
      : String(models[0] || "");
  const model = (opts.model || firstId).trim();
  try {
    const startRes = await fetch(origin + "/api/v1/art/generate", {
      method: "POST",
      headers: { ...headers, "Content-Type": "application/json" },
      body: JSON.stringify({ prompt: "blue circle", model, num_images: 1 }),
      signal: AbortSignal.timeout(INFERENCE_TIMEOUT_MS),
    });
    if (!startRes.ok) return failMsg("art generate failed", new Error("HTTP " + startRes.status));
    const startJson = await startRes.json();
    const jobId = startJson && startJson.job_id ? String(startJson.job_id) : "";
    if (!jobId) return { status: "fail", detail: "art generate returned no job_id" };
    const statusJson = await getJson(
      origin + "/api/v1/art/status/" + encodeURIComponent(jobId),
      headers,
      INFERENCE_TIMEOUT_MS,
    );
    const st = String((statusJson && statusJson.status) || "").toLowerCase();
    if (st === "failed" || st === "error") {
      return { status: "fail", detail: "art job status: " + st };
    }
    const imgRes = await fetch(origin + "/api/v1/art/result/" + encodeURIComponent(jobId), {
      headers: { ...headers, Accept: "image/png" },
      signal: AbortSignal.timeout(INFERENCE_TIMEOUT_MS),
    });
    if (!imgRes.ok) return failMsg("art result failed", new Error("HTTP " + imgRes.status));
    const bytes = (await imgRes.arrayBuffer()).byteLength;
    if (bytes <= 0) return { status: "fail", detail: "art result returned 0 bytes" };
    return { status: "pass", detail: "art engine generated live image (" + bytes + " bytes)" };
  } catch (err) {
    return failMsg("art generate failed", err);
  }
}

export async function probeVoiceModels(origin, opts) {
  const headers = (opts && opts.headers) || {};
  for (const kind of ["stt", "tts"]) {
    try {
      await getJson(origin + "/api/v1/" + kind + "/models", headers);
    } catch (err) {
      return connFail(kind + " models", err);
    }
  }
  if (!opts || !opts.runInference) {
    return {
      status: "not-run",
      detail:
        "reachability only; set UWUCHAT_PARITY_RUN_INFERENCE=1 for live generation (stt, tts reachable)",
    };
  }
  try {
    const ttsRes = await fetch(origin + "/api/v1/tts/synthesize", {
      method: "POST",
      headers: { ...headers, "Content-Type": "application/json" },
      body: JSON.stringify({ text: "hello", voice: "" }),
      signal: AbortSignal.timeout(INFERENCE_TIMEOUT_MS),
    });
    if (!ttsRes.ok) return failMsg("tts synthesize failed", new Error("HTTP " + ttsRes.status));
    const audioBuf = await ttsRes.arrayBuffer();
    if (audioBuf.byteLength <= 0) {
      return { status: "fail", detail: "tts synthesize returned 0 bytes" };
    }
    const form = new FormData();
    form.append("audio", new Blob([audioBuf], { type: "audio/wav" }), "probe.wav");
    const sttRes = await fetch(origin + "/api/v1/stt/transcribe", {
      method: "POST",
      headers,
      body: form,
      signal: AbortSignal.timeout(INFERENCE_TIMEOUT_MS),
    });
    if (!sttRes.ok) return failMsg("stt transcribe failed", new Error("HTTP " + sttRes.status));
    const sttJson = await sttRes.json();
    const transcript = String((sttJson && sttJson.text) || "").trim();
    if (!transcript) return { status: "fail", detail: "stt transcribe returned empty transcript" };
    return { status: "pass", detail: "tts->stt live round-trip succeeded" };
  } catch (err) {
    return failMsg("voice roundtrip failed", err);
  }
}

export async function probeOllamaTags(origin, opts) {
  let json;
  try {
    json = await getJson(origin + "/api/tags");
  } catch (err) {
    return connFail("ollama", err);
  }
  const models = Array.isArray(json.models) ? json.models : [];
  if (!opts || !opts.runInference) {
    return {
      status: "not-run",
      detail:
        "reachability only; set UWUCHAT_PARITY_RUN_INFERENCE=1 for live generation (" +
        models.length +
        " model(s) listed)",
    };
  }
  const firstModel = models[0] ? String(models[0].name || models[0].model || "") : "";
  const model = (opts.model || firstModel).trim();
  if (!model) {
    return {
      status: "not-run",
      detail: "reachable but 0 ollama models listed; cannot run inference probe",
    };
  }
  try {
    const res = await fetch(origin + "/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        model,
        messages: [{ role: "user", content: "Reply with ok." }],
        stream: true,
        options: { num_predict: 8 },
      }),
      signal: AbortSignal.timeout(INFERENCE_TIMEOUT_MS),
    });
    if (!res.ok) return failMsg("ollama stream failed", new Error("HTTP " + res.status));
    const reply = await readNdjsonText(res);
    if (!reply) return { status: "fail", detail: "ollama stream returned empty response" };
    return { status: "pass", detail: "ollama streamed live response (" + model + ")" };
  } catch (err) {
    return failMsg("ollama stream failed", err);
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

export async function probeDeltaSync(serverUrl, opts) {
  if (!serverUrl) {
    return {
      status: "not-run",
      detail: "requires live authenticated credentials / two-client harness",
    };
  }
  try {
    await getJson(serverUrl + "/api/v1/auth/capabilities");
  } catch (err) {
    return connFail("server", err);
  }
  if (opts && typeof opts.syncRunner === "function") {
    return opts.syncRunner(serverUrl, opts);
  }
  return {
    status: "not-run",
    detail: "requires live authenticated credentials / two-client harness",
  };
}

export async function probeDekUnlockRecovery(serverUrl, opts) {
  if (!serverUrl) {
    return {
      status: "not-run",
      detail: "requires live authenticated credentials / two-client harness",
    };
  }
  try {
    await getJson(serverUrl + "/api/v1/auth/capabilities");
  } catch (err) {
    return connFail("server", err);
  }
  if (opts && typeof opts.unlockRunner === "function") {
    return opts.unlockRunner(serverUrl, opts);
  }
  return {
    status: "not-run",
    detail: "requires live authenticated credentials / two-client harness",
  };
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
