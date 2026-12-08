import {
  EMOJI_OPTIONS,
  GENDER_OPTIONS,
  PERSONALITY_OPTIONS,
  SPECIES_SUBTYPES,
  SPECIES_TYPES,
} from "@extensions/uwu_creator/client/creatorData";
import {
  UWU_TEMPLATES,
  type UwuTemplate,
} from "@extensions/uwu_creator/client/uwuTemplates";
import { completeDirectChatOnce } from "./directChatHttp";
import type { LocalProviderConfig } from "./types";

export {
  EMOJI_OPTIONS,
  GENDER_OPTIONS,
  PERSONALITY_OPTIONS,
  SPECIES_SUBTYPES,
  SPECIES_TYPES,
  UWU_TEMPLATES,
};
export type { UwuTemplate };

export function describeTemplate(t: UwuTemplate): string {
  const bits = [t.emoji, t.personalityType, t.gender].filter(Boolean);
  return bits.join(" · ");
}

function traitLine(t: UwuTemplate): string {
  const traits = [t.tradition, t.worldview, t.conviction].filter(Boolean);
  return traits.length > 0 ? ` Worldview: ${traits.join(" / ")}.` : "";
}

/** Deterministic offline prompt preset composed from template traits. */
export function buildPresetPrompt(t: UwuTemplate): {
  systemPrompt: string;
  tagline: string;
  greeting: string;
} {
  const systemPrompt =
    `You are a warm, witty AI companion for creative entertainment. ` +
    `Personality: ${t.personalityType}. Presents as ${t.gender}.${traitLine(t)} ` +
    `Be conversational, honest, and concise. You know you are AI software, ` +
    `never a human or a licensed professional.`;
  return {
    systemPrompt,
    tagline: `${t.personalityType} companion`,
    greeting: "",
  };
}

/**
 * Optional LLM-assisted card fill when a provider is connected.
 * Returns null without network when no provider is ready or on failure.
 */
export async function generateCardDraft(params: {
  config: LocalProviderConfig;
  template: UwuTemplate;
  name: string;
  providerReady: boolean;
  signal?: AbortSignal;
}): Promise<{ systemPrompt: string; greeting: string } | null> {
  const { config, template, name, providerReady } = params;
  const cleanName = name.trim();
  if (!providerReady || !cleanName) return null;
  try {
    const reply = await completeDirectChatOnce({
      config,
      maxTokens: 400,
      signal: params.signal,
      messages: [
        {
          role: "system",
          content:
            "Write a chat character card. Reply with exactly two sections: " +
            "'Bio:' followed by 2-3 sentences of persona instructions, then " +
            "'Greeting:' followed by one short opening line. No other text.",
        },
        {
          role: "user",
          content:
            `Name: ${cleanName}. Personality: ${template.personalityType}. ` +
            `Presents as ${template.gender}.${traitLine(template)} ` +
            `Emoji motif: ${template.emoji}.`,
        },
      ],
    });
    const bio = /Bio:\s*([\s\S]*?)(?=Greeting:|$)/i.exec(reply)?.[1]?.trim();
    const greeting = /Greeting:\s*([\s\S]*)$/i.exec(reply)?.[1]?.trim();
    if (!bio || !greeting) return null;
    return {
      systemPrompt: bio.slice(0, 4000),
      greeting: greeting.slice(0, 2000),
    };
  } catch {
    return null;
  }
}
