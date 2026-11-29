// Art model options: also consumed by generic settings panels (e.g.
// the LLM settings precision dropdown reuses this list), so this
// stays in the framework even though most of the art API surface
// moved to projects/airunner-art/client/api/art.ts (plan phase 3b,
// issue #257).
import { request } from "./client-base";

export interface ArtVersionInfo {
  name: string;
  models: { label: string; value: string }[];
  schedulers: { label: string; value: string }[];
}

export interface ArtOptionsResponse {
  versions: ArtVersionInfo[];
  precisions: { label: string; value: string }[];
}

export async function getArtModelOptions(): Promise<ArtOptionsResponse> {
  return request<ArtOptionsResponse>("GET", "/api/v1/art/options");
}
