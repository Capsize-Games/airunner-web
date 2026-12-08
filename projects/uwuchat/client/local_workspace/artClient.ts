import { validateDirectOrigin } from "./urlValidation";

export interface ArtModel {
  id: string;
}

export interface ArtJobStart {
  jobId: string;
}

export interface GenerateArtOptions {
  origin: string;
  token: string;
  prompt: string;
  model: string;
  signal?: AbortSignal;
  onJobId?: (jobId: string) => void;
  onProgress?: (progress: number) => void;
}

function authHeaders(token: string): Record<string, string> {
  const headers: Record<string, string> = {};
  if (token.trim()) {
    headers.Authorization = `Bearer ${token.trim()}`;
    headers["X-AIRunner-Token"] = token.trim();
  }
  return headers;
}

function sleepWithAbort(ms: number, signal?: AbortSignal): Promise<void> {
  if (signal?.aborted) return Promise.reject(new Error("Generation stopped."));
  return new Promise((resolve, reject) => {
    const onAbort = () => {
      clearTimeout(timer);
      reject(new Error("Generation stopped."));
    };
    const timer = setTimeout(() => {
      signal?.removeEventListener("abort", onAbort);
      resolve();
    }, ms);
    signal?.addEventListener("abort", onAbort, { once: true });
  });
}

export async function listArtModels(
  origin: string,
  token: string,
): Promise<string[]> {
  const base = validateDirectOrigin("airunner", origin);
  const res = await fetch(`${base}/api/v1/art/models`, {
    headers: authHeaders(token),
  });
  if (!res.ok) throw new Error(`Art models failed: ${res.status}.`);
  const json = (await res.json()) as {
    data?: Array<{ id?: string }>;
    models?: Array<{ id?: string; name?: string; path?: string }>;
  };
  const fromData = (json.data ?? []).map((m) => String(m.id ?? ""));
  const fromModels = (json.models ?? []).map((m) =>
    String(m.path || m.id || m.name || ""),
  );
  return [...new Set([...fromData, ...fromModels].filter(Boolean))];
}

export async function startArtJob(
  origin: string,
  token: string,
  prompt: string,
  model: string,
  signal?: AbortSignal,
): Promise<string> {
  const base = validateDirectOrigin("airunner", origin);
  const res = await fetch(`${base}/api/v1/art/generate`, {
    method: "POST",
    headers: { ...authHeaders(token), "Content-Type": "application/json" },
    signal,
    body: JSON.stringify({ prompt, model, num_images: 1 }),
  });
  if (!res.ok) throw new Error(`Image generation failed: ${res.status}.`);
  const json = (await res.json()) as { job_id?: string };
  if (!json.job_id) throw new Error("Art engine returned no job ID.");
  return json.job_id;
}

export async function artJobStatusDetail(
  origin: string,
  token: string,
  jobId: string,
  signal?: AbortSignal,
): Promise<{ status: string; progress?: number }> {
  const base = validateDirectOrigin("airunner", origin);
  const res = await fetch(
    `${base}/api/v1/art/status/${encodeURIComponent(jobId)}`,
    { headers: authHeaders(token), signal },
  );
  if (!res.ok) throw new Error(`Art status failed: ${res.status}.`);
  const json = (await res.json()) as { status?: string; progress?: unknown };
  const progress =
    typeof json.progress === "number" && Number.isFinite(json.progress)
      ? json.progress
      : undefined;
  return { status: String(json.status ?? "unknown"), progress };
}

export async function artJobStatus(
  origin: string,
  token: string,
  jobId: string,
): Promise<string> {
  const detail = await artJobStatusDetail(origin, token, jobId);
  return detail.status;
}

export async function fetchArtResult(
  origin: string,
  token: string,
  jobId: string,
  signal?: AbortSignal,
): Promise<Blob> {
  const base = validateDirectOrigin("airunner", origin);
  const res = await fetch(
    `${base}/api/v1/art/result/${encodeURIComponent(jobId)}`,
    { headers: { ...authHeaders(token), Accept: "image/png" }, signal },
  );
  if (!res.ok) throw new Error(`Art result failed: ${res.status}.`);
  return await res.blob();
}

export async function cancelArtJob(
  origin: string,
  token: string,
  jobId: string,
): Promise<void> {
  const base = validateDirectOrigin("airunner", origin);
  const res = await fetch(
    `${base}/api/v1/art/cancel/${encodeURIComponent(jobId)}`,
    { method: "DELETE", headers: authHeaders(token) },
  );
  if (!res.ok) throw new Error(`Art cancel failed: ${res.status}.`);
}

export async function pollArtJob(
  origin: string,
  token: string,
  jobId: string,
  signal?: AbortSignal,
  onProgress?: (progress: number) => void,
): Promise<void> {
  for (let i = 0; i < 120; i += 1) {
    if (signal?.aborted) throw new Error("Generation stopped.");
    const detail = await artJobStatusDetail(origin, token, jobId, signal);
    if (detail.progress !== undefined) onProgress?.(detail.progress);
    const status = detail.status.toLowerCase();
    if (status.includes("succeed") || status.includes("done")) return;
    if (status.includes("fail") || status.includes("error")) {
      throw new Error("Image generation failed.");
    }
    if (status.includes("cancel")) {
      throw new Error("Generation stopped.");
    }
    await sleepWithAbort(1000, signal);
  }
  throw new Error("Image generation timed out.");
}

export async function generateArtImage(
  opts: GenerateArtOptions,
): Promise<{ jobId: string; blob: Blob }> {
  const { origin, token, prompt, model, signal, onJobId, onProgress } = opts;
  const jobId = await startArtJob(origin, token, prompt, model, signal);
  onJobId?.(jobId);
  try {
    if (signal?.aborted) throw new Error("Generation stopped.");
    await pollArtJob(origin, token, jobId, signal, onProgress);
    const blob = await fetchArtResult(origin, token, jobId, signal);
    return { jobId, blob };
  } catch (err) {
    if (signal?.aborted) {
      await cancelArtJob(origin, token, jobId).catch(() => {});
    }
    throw err;
  }
}
