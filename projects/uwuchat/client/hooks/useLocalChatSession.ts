import { useCallback, useEffect, useRef, useState } from "react";
import {
  buildAssembledContext,
  persistRollingSummary,
} from "../local_workspace/assembledChat";
import { detectCrisisTheme } from "../local_workspace/crisisDetector";
import { buildChatMessages } from "../local_workspace/chatPayload";
import {
  streamDirectChat,
  type DirectChatMessage,
  type VisionImageInput,
} from "../local_workspace/directChatClient";
import { messageText } from "../local_workspace/types";
import type {
  LocalCharacter,
  LocalMessage,
  LocalProviderConfig,
} from "../local_workspace/types";
import { uuidv4 } from "../local_workspace/uuid";

interface SessionOpts {
  char: LocalCharacter | undefined;
  provider: LocalProviderConfig;
  providerReady: boolean;
  sendBlocked: boolean;
  activeMessages: LocalMessage[];
  setThreadMessages: (
    charId: string,
    updater: (prev: LocalMessage[]) => LocalMessage[],
  ) => void;
  regenerateFrom: (charId: string, msgId: string) => void;
  onCrisis: () => void;
  requestFailedText: string;
  personaBlock?: string;
  visionImages?: VisionImageInput[];
  visionCapable?: boolean;
  onAssistantReply?: (text: string, reasoning: string) => void;
}

function settleReply(
  set: SessionOpts["setThreadMessages"],
  charId: string,
  replyId: string,
  aborted: boolean,
  errorText: string,
): void {
  if (aborted) {
    set(charId, (prev) =>
      prev.filter((m) => m.id !== replyId || Boolean(messageText(m).trim())),
    );
    return;
  }
  set(charId, (prev) =>
    prev.map((m) =>
      m.id === replyId
        ? { ...m, parts: [{ kind: "text", text: errorText }], error: true }
        : m,
    ),
  );
}

export function useLocalChatSession(opts: SessionOpts) {
  const [streaming, setStreaming] = useState(false);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => () => abortRef.current?.abort(), []);

  const runGeneration = useCallback(
    async (char: LocalCharacter, history: LocalMessage[]) => {
      const replyId = `bot-${uuidv4()}`;
      const controller = new AbortController();
      abortRef.current = controller;
      setStreaming(true);
      opts.setThreadMessages(char.id, (prev) => [
        ...prev,
        {
          id: replyId,
          role: "assistant",
          parts: [{ kind: "text", text: "" }],
          createdAt: new Date().toISOString(),
        },
      ]);
      const updateAcc = (acc: string) => {
        opts.setThreadMessages(char.id, (prev) =>
          prev.map((m) =>
            m.id === replyId
              ? { ...m, parts: [{ kind: "text", text: acc }] }
              : m,
          ),
        );
      };
      let preparedMessages:
        | Array<DirectChatMessage | Record<string, unknown>>
        | undefined;
      try {
        const assembled = buildAssembledContext({
          character: char,
          history,
          provider: opts.provider,
          persona: opts.personaBlock,
        }).messages;
        const visionList = opts.visionImages ?? [];
        if (
          visionList.length > 0 &&
          opts.visionCapable &&
          opts.provider.kind !== "airunner"
        ) {
          const systems = assembled.filter((m) => m.role === "system");
          const tail = buildChatMessages(
            "",
            "",
            history,
            visionList,
            true,
            false,
          );
          preparedMessages = [...systems, ...tail];
        } else {
          preparedMessages = assembled;
        }
      } catch {
        preparedMessages = undefined;
      }
      try {
        const onTokenWithReason = Object.assign(updateAcc, {
          reasoning: "",
        });
        const full = await streamDirectChat({
          config: opts.provider,
          character: char,
          history,
          preparedMessages,
          signal: controller.signal,
          onToken: onTokenWithReason,
          onReasoning: (acc) => {
            opts.setThreadMessages(char.id, (prev) =>
              prev.map((m) =>
                m.id === replyId ? { ...m, reasoning: acc } : m,
              ),
            );
          },
          personaBlock: opts.personaBlock,
          visionImages: opts.visionImages,
          visionCapable: opts.visionCapable,
        });
        const reasoning =
          (onTokenWithReason as { reasoning?: string }).reasoning ?? "";
        if (controller.signal.aborted && !full.trim() && !reasoning.trim()) {
          opts.setThreadMessages(char.id, (prev) =>
            prev.filter((m) => m.id !== replyId),
          );
          return;
        }
        if (detectCrisisTheme(`${full}\n${reasoning}`)) opts.onCrisis();
        opts.onAssistantReply?.(full, reasoning);
        persistRollingSummary({
          character: char,
          finalHistory: [
            ...history,
            {
              id: replyId,
              role: "assistant",
              parts: [{ kind: "text", text: full }],
              reasoning: reasoning || undefined,
              createdAt: new Date().toISOString(),
            },
          ],
          provider: opts.provider,
        });
      } catch (err) {
        const text =
          err instanceof Error ? err.message : opts.requestFailedText;
        settleReply(
          opts.setThreadMessages,
          char.id,
          replyId,
          controller.signal.aborted,
          text,
        );
        return;
      } finally {
        abortRef.current = null;
        setStreaming(false);
      }
    },
    [opts],
  );

  const stop = useCallback(() => abortRef.current?.abort(), []);

  const send = useCallback(
    async (text: string) => {
      const trimmed = text.trim();
      if (!trimmed || streaming || !opts.char || opts.sendBlocked) return;
      if (detectCrisisTheme(trimmed)) opts.onCrisis();
      const userMsg: LocalMessage = {
        id: `usr-${uuidv4()}`,
        role: "user",
        parts: [{ kind: "text", text: trimmed }],
        createdAt: new Date().toISOString(),
      };
      const nextHistory = [...opts.activeMessages, userMsg];
      opts.setThreadMessages(opts.char.id, (prev) => [...prev, userMsg]);
      await runGeneration(opts.char, nextHistory);
    },
    [opts, runGeneration, streaming],
  );

  const regenerateLast = useCallback(async () => {
    if (streaming || !opts.char || opts.activeMessages.length === 0) return;
    const trimmed = [...opts.activeMessages];
    const last = trimmed[trimmed.length - 1];
    if (last?.role === "assistant") trimmed.pop();
    if (!trimmed.some((m) => m.role === "user")) return;
    if (last?.role === "assistant") {
      const dropped = last.id;
      opts.setThreadMessages(opts.char.id, (prev) =>
        prev.filter((m) => m.id !== dropped),
      );
    }
    await runGeneration(opts.char, trimmed);
  }, [opts, runGeneration, streaming]);

  const retryMessage = useCallback(
    async (msgId: string) => {
      if (streaming || !opts.char) return;
      opts.setThreadMessages(opts.char.id, (prev) =>
        prev.filter((m) => m.id !== msgId),
      );
      const history = opts.activeMessages.filter((m) => m.id !== msgId);
      await runGeneration(opts.char, history);
    },
    [opts, runGeneration, streaming],
  );

  const regenerateFromMsg = useCallback(
    async (char: LocalCharacter, trunk: LocalMessage[], msgId: string) => {
      if (streaming) return;
      opts.regenerateFrom(char.id, msgId);
      await runGeneration(char, trunk);
    },
    [opts, runGeneration, streaming],
  );

  return {
    streaming,
    stop,
    send,
    generate: runGeneration,
    regenerateLast,
    retryMessage,
    regenerateFromMsg,
  };
}
