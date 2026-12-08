import { useCallback } from "react";
import { useTranslation } from "react-i18next";
import { addFact, deleteFact, listFacts } from "../local_workspace/memory";
import {
  runSlashCommand,
  type McpServiceView,
} from "../local_workspace/toolBroker";
import {
  SLASH_COMMANDS,
  parseSlashInput,
  type CharacterLike,
} from "../local_workspace/tools";
import type {
  LocalCharacter,
  LocalMessage,
  LocalProviderConfig,
  MessagePart,
} from "../local_workspace/types";
import { uuidv4 } from "../local_workspace/uuid";
import { loadSearchEndpoint } from "../local_workspace/workspaceStore";

function localizeSlashText(
  raw: string,
  command: string,
  t: (key: string, opts?: Record<string, unknown>) => string,
): string {
  if (
    raw === "search.refused_no_permission" ||
    raw === "memory.refused" ||
    raw === "image.refused"
  ) {
    return t("localChat.commands.refused");
  }
  if (raw === "search.no_endpoint_configured") return t("localChat.commands.no_endpoint");
  if (raw === "search.cors_or_network_blocked") return t("localChat.commands.cors_blocked");
  if (raw === "image.unavailable") return t("localChat.art.airunner_only");
  if (raw === "memory.empty_fact") return t("localChat.commands.missing_arg", { command });
  if (raw === "search.no_results") return t("localChat.search.no_results");
  if (raw.startsWith("memory.ok:")) {
    return command === "forget"
      ? t("localChat.commands.memory_forgotten")
      : t("localChat.commands.memory_saved");
  }
  return raw;
}

export function useLocalSlashCommands(params: {
  char: LocalCharacter | undefined;
  provider: LocalProviderConfig;
  activeBranch: string | null;
  appendMessage: (charId: string, msg: LocalMessage) => void;
  generateSlashImage: (
    prompt: string,
  ) => Promise<{ blobId: string; mime: string; name: string }>;
}) {
  const { char, provider, activeBranch, appendMessage, generateSlashImage } = params;
  const { t } = useTranslation();

  const runSlash = useCallback(
    async (text: string) => {
      if (!char) return;
      const branchId = activeBranch ?? undefined;
      appendMessage(char.id, {
        id: `local-${uuidv4()}`,
        role: "user",
        parts: [{ kind: "text", text }],
        branchId,
        createdAt: new Date().toISOString(),
      });
      const parsed = parseSlashInput(text);
      if (!parsed || !parsed.ok || !parsed.name) {
        const msg = parsed?.error.startsWith("missing_arg:")
          ? t("localChat.commands.missing_arg", {
              command: parsed.error.slice("missing_arg:".length),
            })
          : t("localChat.commands.unknown_hint");
        appendMessage(char.id, {
          id: `local-${uuidv4()}`,
          role: "assistant",
          parts: [{ kind: "text", text: msg }],
          branchId,
          createdAt: new Date().toISOString(),
        });
        return;
      }

      const generatedImages: MessagePart[] = [];
      const isAirunner = provider.kind === "airunner";
      const mcpServices: McpServiceView[] = isAirunner
        ? [
            {
              id: "airunner",
              label: "AI Runner Local",
              status: "connected",
              toolCount: 2,
              tools: ["image", "search"],
            },
          ]
        : [];
      const skills = SLASH_COMMANDS.map((d) => ({
        id: d.name,
        description: d.hint,
      }));
      const proxyBaseUrl = isAirunner
        ? provider.baseUrl.replace(/\/+$/, "").replace(/\/v1$/, "")
        : undefined;

      try {
        const res = await runSlashCommand(parsed.name, parsed.arg, {
          character: char as unknown as CharacterLike,
          searchEndpoint: loadSearchEndpoint(),
          proxyBaseUrl,
          mcpServices,
          skills,
          requestImage: isAirunner
            ? async (prompt) => {
                const img = await generateSlashImage(prompt);
                generatedImages.push({
                  kind: "image",
                  blobId: img.blobId,
                  mime: img.mime,
                  name: img.name,
                });
                return t("localChat.art.ready_note");
              }
            : undefined,
          listMemories: () => listFacts(char.id).map((f) => f.text),
          remember: (fact) => {
            addFact(char.id, fact);
          },
          forget: (fact) => {
            for (const entry of listFacts(char.id)) {
              if (entry.text === fact) deleteFact(entry.id);
            }
          },
        });
        const localized = localizeSlashText(res.text, parsed.name, t);
        const suffix = res.sources?.length
          ? `\n${res.sources.map((u) => `- ${u}`).join("\n")}`
          : "";
        appendMessage(char.id, {
          id: `local-${uuidv4()}`,
          role: "assistant",
          parts: [
            { kind: "text", text: `${localized}${suffix}` },
            ...res.parts,
            ...generatedImages,
          ],
          branchId,
          createdAt: new Date().toISOString(),
        });
      } catch (err) {
        appendMessage(char.id, {
          id: `local-${uuidv4()}`,
          role: "assistant",
          parts: [
            {
              kind: "text",
              text: err instanceof Error ? err.message : t("localChat.art.failed"),
            },
          ],
          error: true,
          branchId,
          createdAt: new Date().toISOString(),
        });
      }
    },
    [activeBranch, appendMessage, char, generateSlashImage, provider, t],
  );

  return { runSlash };
}
