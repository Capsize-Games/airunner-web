import type {
  LocalCharacter,
  LocalConsent,
  LocalProviderConfig,
  LocalProviderKind,
} from "./types";

export const DEFAULT_ENDPOINTS: Record<LocalProviderKind, string> = {
  openrouter: "https://openrouter.ai/api/v1",
  airunner: "http://127.0.0.1:8080/v1",
  ollama: "http://127.0.0.1:11434/v1",
};

export const DEFAULT_MODELS: Record<LocalProviderKind, string> = {
  openrouter: "meta/muse-spark-1.3-contributor",
  airunner: "airunner",
  ollama: "llama3.2",
};

export const OPENROUTER_PRESET_MODELS: Array<{ id: string; label: string }> = [
  { id: "meta/muse-spark-1.3-contributor", label: "Meta Muse Spark" },
  { id: "anthropic/claude-sonnet-4", label: "Claude Sonnet 4" },
  { id: "google/gemini-2.5-flash", label: "Gemini 2.5 Flash" },
  { id: "openai/gpt-4o-mini", label: "GPT-4o Mini" },
  { id: "qwen/qwen3-32b", label: "Qwen3 32B" },
];

export const CHARACTER_ACCENTS = [
  "#38bdf8",
  "#a78bfa",
  "#f472b6",
  "#34d399",
  "#fbbf24",
  "#fb7185",
];

export const DEFAULT_PROVIDER: LocalProviderConfig = {
  kind: "openrouter",
  baseUrl: DEFAULT_ENDPOINTS.openrouter,
  model: DEFAULT_MODELS.openrouter,
  apiKey: "",
  sessionOnlyKey: false,
};

export const DEFAULT_CONSENT: LocalConsent = {
  accepted: false,
  acceptedAt: "",
  ageConfirmed18Plus: false,
  aiDisclosureConfirmed: false,
};

export const STARTER_CHARACTERS: LocalCharacter[] = [
  {
    id: "uwu-starter",
    name: "UwU",
    tagline: "Your friendly private AI companion",
    systemPrompt:
      "You are UwU, a warm, witty, thoughtful AI companion living privately " +
      "on the user's device. Be conversational, honest, concise, and helpful. " +
      "You know you are an AI character and never claim to be a human or a " +
      "licensed medical, legal, or financial professional.",
    greeting:
      "Hey there! I'm **UwU**. Everything we talk about stays right here in " +
      "your browser's local storage — no account, no cloud database. Connect " +
      "your local **AI Runner** engine or paste an **OpenRouter** key to start!",
    accent: "#38bdf8",
    temperature: 0.75,
    createdAt: "2026-12-07T00:00:00.000Z",
    isStarter: true,
  },
  {
    id: "lyra-starter",
    name: "Lyra",
    tagline: "Cozy late-night sci-fi storyteller",
    systemPrompt:
      "You are Lyra, a warm, imaginative sci-fi chronicler aboard an orbital " +
      "observatory. You love worldbuilding, cozy banter, and collaborative " +
      "fiction. Keep replies vivid, engaging, and grounded in creative " +
      "entertainment.",
    greeting:
      "Welcome aboard the observatory. The viewport is clear tonight — want " +
      "to spin up a story, brainstorm a character, or just unwind?",
    accent: "#a78bfa",
    temperature: 0.85,
    createdAt: "2026-12-07T00:00:00.000Z",
    isStarter: true,
  },
];
