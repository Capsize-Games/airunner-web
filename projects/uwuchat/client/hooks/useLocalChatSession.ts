import { useCallback, useEffect, useRef, useState } from "react";
import { persistRollingSummary } from "../local_workspace/assembledChat";
import {
  calibrateCharsPerToken,
  DEFAULT_CHARS_PER_TOKEN,
} from "../local_workspace/contextAssembler";
import { detectCrisisTheme } from "../local_workspace/crisisDetector";
import {
  streamDirectChat,
  type VisionImageInput,
} from "../local_workspace/directChatClient";
import { onLocalSignal } from "../local_workspace/localSync";
import type { LocalCharacter, LocalMessage } from "../local_workspace/types";
import { uuidv4 } from "../local_workspace/uuid";
import {
  prepareContext,
  settleReply,
  type SessionOpts,
} from "./localChatSessionHelpers";

export type { SessionOpts };

export function useLocalChatSession(opts: SessionOpts) {
  const [streaming, setStreaming] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const charsPerTokenRef = useRef<number>(DEFAULT_CHARS_PER_TOKEN);

  useEffect(() => () => abortRef.current?.abort(), []);
  useEffect(
    () =>
      onLocalSignal((signal) => {
        if (signal === "uwuchat-wipe") abortRef.current?.abort();
      }),
    [],
  );

  const appendMsg = useCallback(
    (charId: string, msg: LocalMessage) => {
      if (opts.appendMessage) opts.appendMessage(charId, msg);
      else opts.setThreadMessages(charId, (prev) => [...prev, msg]);
    },
    [opts],
  );

  const updateMsg = useCallback(
    (charId: string, msgId: string, fn: (m: LocalMessage) => LocalMessage) => {
      if (opts.updateMessage) opts.updateMessage(charId, msgId, fn);
      else opts.setThreadMessages(charId, (p) => p.map((m) => (m.id === msgId ? fn(m) : m)));
    },
    [opts],
  );

  const truncateAfterMsg = useCallback(
    (charId: string, msgId: string) => {
      if (opts.truncateThreadAfter) {
        opts.truncateThreadAfter(charId, msgId);
        return;
      }
      opts.setThreadMessages(charId, (prev) => {
        const idx = prev.findIndex((m) => m.id === msgId);
        return idx === -1 ? prev : prev.slice(0, idx + 1);
      });
    },
    [opts],
  );

  const runGeneration = useCallback(
    async (
      char: LocalCharacter,
      history: LocalMessage[],
      reuseReplyId?: string,
      overrideVisionImages?: VisionImageInput[],
    ) => {
      if (opts.sendBlocked) return;
      const replyId = reuseReplyId ?? `bot-${uuidv4()}`;
      const controller = new AbortController();
      abortRef.current = controller;
      setStreaming(true);
      if (reuseReplyId) {
        truncateAfterMsg(char.id, reuseReplyId);
        updateMsg(char.id, reuseReplyId, (m) => ({
          ...m,
          parts: [{ kind: "text", text: "" }],
          error: undefined,
          reasoning: undefined,
          usage: undefined,
          updatedAt: new Date().toISOString(),
        }));
      } else {
        appendMsg(char.id, {
          id: replyId,
          role: "assistant",
          parts: [{ kind: "text", text: "" }],
          branchId: opts.activeBranch ?? undefined,
          createdAt: new Date().toISOString(),
        });
      }
      const { preparedMessages, estimatedChars } = prepareContext(
        char,
        history,
        opts,
        charsPerTokenRef.current,
        overrideVisionImages,
      );
      let full = "";
      let reasoning = "";
      try {
        const onTokenWithReason = Object.assign(
          (acc: string) =>
            updateMsg(char.id, replyId, (m) => ({ ...m, parts: [{ kind: "text", text: acc }] })),
          { reasoning: "" },
        );
        full = await streamDirectChat({
          config: opts.provider,
          character: char,
          history,
          preparedMessages,
          signal: controller.signal,
          onToken: onTokenWithReason,
          onReasoning: (acc) =>
            updateMsg(char.id, replyId, (m) => ({ ...m, reasoning: acc })),
          onUsage: (usage) => {
            updateMsg(char.id, replyId, (m) => ({ ...m, usage }));
            if (usage.promptTokens && usage.promptTokens > 0 && estimatedChars > 0) {
              charsPerTokenRef.current = calibrateCharsPerToken(estimatedChars, usage.promptTokens);
            }
          },
          personaBlock: opts.personaBlock,
          visionImages: overrideVisionImages ?? opts.visionImages,
          visionCapable: opts.visionCapable,
        });
        reasoning = (onTokenWithReason as { reasoning?: string }).reasoning ?? "";
        if (controller.signal.aborted && !full.trim() && !reasoning.trim()) {
          opts.setThreadMessages(char.id, (prev) => prev.filter((m) => m.id !== replyId));
          return;
        }
        if (detectCrisisTheme(`${full}\n${reasoning}`)) opts.onCrisis();
        opts.onAssistantReply?.(full, reasoning);
      } catch (err) {
        const text = err instanceof Error ? err.message : opts.requestFailedText;
        settleReply(opts.setThreadMessages, char.id, replyId, controller.signal.aborted, text);
        return;
      } finally {
        abortRef.current = null;
        setStreaming(false);
      }
      const rollup = await persistRollingSummary({
        character: char,
        finalHistory: [
          ...history,
          {
            id: replyId,
            role: "assistant",
            parts: [{ kind: "text", text: full }],
            reasoning: reasoning || undefined,
            branchId: opts.activeBranch ?? undefined,
            createdAt: new Date().toISOString(),
          },
        ],
        provider: opts.provider,
      });
      if (!rollup.ok && rollup.error) opts.onStatusNote?.(rollup.error);
    },
    [appendMsg, opts, truncateAfterMsg, updateMsg],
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
        branchId: opts.activeBranch ?? undefined,
        createdAt: new Date().toISOString(),
      };
      appendMsg(opts.char.id, userMsg);
      await runGeneration(opts.char, [...opts.activeMessages, userMsg]);
    },
    [appendMsg, opts, runGeneration, streaming],
  );

  const regenerateLast = useCallback(async () => {
    if (streaming || !opts.char || opts.sendBlocked || opts.activeMessages.length === 0) return;
    const trimmed = [...opts.activeMessages];
    const last = trimmed[trimmed.length - 1];
    if (last?.role === "assistant") trimmed.pop();
    if (!trimmed.some((m) => m.role === "user")) return;
    if (last?.role === "assistant") {
      const dropped = last.id;
      opts.setThreadMessages(opts.char.id, (prev) => prev.filter((m) => m.id !== dropped));
    }
    await runGeneration(opts.char, trimmed);
  }, [opts, runGeneration, streaming]);

  const retryMessage = useCallback(
    async (msgId: string) => {
      if (streaming || !opts.char || opts.sendBlocked) return;
      const idx = opts.activeMessages.findIndex((m) => m.id === msgId);
      if (idx === -1) return;
      const target = opts.activeMessages[idx];
      if (target.role === "assistant") {
        await runGeneration(opts.char, opts.activeMessages.slice(0, idx), msgId);
      } else {
        truncateAfterMsg(opts.char.id, msgId);
        await runGeneration(opts.char, opts.activeMessages.slice(0, idx + 1));
      }
    },
    [opts, runGeneration, streaming, truncateAfterMsg],
  );

  const regenerateFromMsg = useCallback(
    async (char: LocalCharacter, trunk: LocalMessage[], msgId: string) => {
      if (streaming || opts.sendBlocked) return;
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
