import { useCallback, useEffect, useRef, useState } from "react";
import {
  buildAssembledContext,
  persistRollingSummary,
} from "../local_workspace/assembledChat";
import { detectCrisisTheme } from "../local_workspace/crisisDetector";
import { streamDirectChat } from "../local_workspace/directChatClient";
import { messageText } from "../local_workspace/types";
import type {
  LocalCharacter,
  LocalMessage,
  LocalProviderConfig,
} from "../local_workspace/types";

interface GenerationDeps {
  provider: LocalProviderConfig;
  setThreadMessages: (
    charId: string,
    updater: (prev: LocalMessage[]) => LocalMessage[],
  ) => void;
  onCrisis: () => void;
  requestFailedText: string;
}

function failedReply(
  replyId: string,
  text: string,
): (prev: LocalMessage[]) => LocalMessage[] {
  return (prev) =>
    prev.map((m) =>
      m.id === replyId
        ? { ...m, parts: [{ kind: "text", text }], error: true }
        : m,
    );
}

/** Token-budgeted generation with rolling summary persistence. */
export function useLocalGeneration(deps: GenerationDeps) {
  const { provider, setThreadMessages, onCrisis, requestFailedText } = deps;
  const [streaming, setStreaming] = useState(false);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => () => abortRef.current?.abort(), []);

  const stop = useCallback(() => {
    abortRef.current?.abort();
  }, []);

  const runGeneration = useCallback(
    async (params: { character: LocalCharacter; history: LocalMessage[] }) => {
      const { character, history } = params;
      const replyId = `bot-${Date.now()}`;
      const controller = new AbortController();
      abortRef.current = controller;
      setStreaming(true);
      setThreadMessages(character.id, (prev) => [
        ...prev,
        {
          id: replyId,
          role: "assistant",
          parts: [{ kind: "text", text: "" }],
          createdAt: new Date().toISOString(),
        },
      ]);
      const prepared = buildAssembledContext({ character, history, provider });
      try {
        const full = await streamDirectChat({
          config: provider,
          character,
          history,
          preparedMessages: prepared.messages,
          signal: controller.signal,
          onToken: (acc) => {
            setThreadMessages(character.id, (prev) =>
              prev.map((m) =>
              m.id === replyId ? { ...m, parts: [{ kind: "text", text: acc }] } : m,
            ),
            );
          },
        });
        if (controller.signal.aborted) {
          if (!full.trim()) {
            setThreadMessages(character.id, (prev) =>
              prev.filter((m) => m.id !== replyId),
            );
          }
          return;
        }
        if (detectCrisisTheme(full)) onCrisis();
        persistRollingSummary({
          character,
          provider,
          finalHistory: [
            ...history,
            {
              id: replyId,
              role: "assistant",
              parts: [{ kind: "text", text: full }],
              createdAt: new Date().toISOString(),
            },
          ],
        });
      } catch (err) {
        if (controller.signal.aborted) {
          setThreadMessages(character.id, (prev) =>
            prev.filter(
            (m) => m.id !== replyId || Boolean(messageText(m).trim()),
          ),
          );
          return;
        }
        const text = err instanceof Error ? err.message : requestFailedText;
        setThreadMessages(character.id, failedReply(replyId, text));
      } finally {
        abortRef.current = null;
        setStreaming(false);
      }
    },
    [provider, setThreadMessages, onCrisis, requestFailedText],
  );

  return { streaming, runGeneration, stop };
}
