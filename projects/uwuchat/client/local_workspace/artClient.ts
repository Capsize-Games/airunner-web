import { validateDirectOrigin } from "./urlValidation";

export interface ArtModel {
  id: string;
}

export interface ArtJobStart {
  jobId: string;
}

function authHeaders(token: string): Record<string, string> {
  const headers: Record<string, string> = {};
  if (token.trim()) {
    headers.Authorization = `Bearer ${token.trim()}`;
    headers["X-AIRunner-Token"] = token.trim();
  }
  return headers;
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
  const json = (await res.json()) as { data?: Array<{ id?: string }> };
  return (json.data ?? []).map((m) => String(m.id ?? "")).filter(Boolean);
}

export async function startArtJob(
  origin: string,
  token: string,
  prompt: string,
  model: string,
): Promise<string> {
  const base = validateDirectOrigin("airunner", origin);
  const res = await fetch(`${base}/api/v1/art/generate`, {
    method: "POST",
    headers: { ...authHeaders(token), "Content-Type": "application/json" },
    body: JSON.stringify({ prompt, model, num_images: 1 }),
  });
  if (!res.ok) throw new Error(`Image generation failed: ${res.status}.`);
  const json = (await res.json()) as { job_id?: string };
  if (!json.job_id) throw new Error("Art engine returned no job ID.");
  return json.job_id;
}

export async function artJobStatus(
  origin: string,
  token: string,
  jobId: string,
): Promise<string> {
  const base = validateDirectOrigin("airunner", origin);
  const res = await fetch(
    `${base}/api/v1/art/status/${encodeURIComponent(jobId)}`,
    { headers: authHeaders(token) },
  );
  if (!res.ok) throw new Error(`Art status failed: ${res.status}.`);
  const json = (await res.json()) as { status?: string };
  return String(json.status ?? "unknown");
}

export async function fetchArtResult(
  origin: string,
  token: string,
  jobId: string,
): Promise<Blob> {
  const base = validateDirectOrigin("airunner", origin);
  const res = await fetch(
    `${base}/api/v1/art/result/${encodeURIComponent(jobId)}`,
    { headers: { ...authHeaders(token), Accept: "image/png" } },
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
): Promise<void> {
  for (let i = 0; i < 120; i += 1) {
    if (signal?.aborted) throw new Error("Generation stopped.");
    const status = (await artJobStatus(origin, token, jobId)).toLowerCase();
    if (status.includes("succeed") || status.includes("done")) return;
    if (status.includes("fail") || status.includes("error")) {
      throw new Error("Image generation failed.");
    }
    await new Promise((r) => setTimeout(r, 1000));
  }
  throw new Error("Image generation timed out.");
}
