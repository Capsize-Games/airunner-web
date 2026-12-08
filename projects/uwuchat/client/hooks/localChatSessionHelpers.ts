import { buildAssembledContext } from "../local_workspace/assembledChat";
import { buildChatMessages } from "../local_workspace/chatPayload";
import { messageTextOf } from "../local_workspace/contextAssembler";
import type {
  DirectChatMessage,
  VisionImageInput,
} from "../local_workspace/directChatClient";
import { messageText } from "../local_workspace/types";
import type {
  LocalCharacter,
  LocalMessage,
  LocalProviderConfig,
} from "../local_workspace/types";

export interface SessionOpts {
  char: LocalCharacter | undefined;
  provider: LocalProviderConfig;
  providerReady: boolean;
  sendBlocked: boolean;
  activeBranch?: string | null;
  activeMessages: LocalMessage[];
  setThreadMessages: (
    charId: string,
    updater: (prev: LocalMessage[]) => LocalMessage[],
  ) => void;
  appendMessage?: (charId: string, msg: LocalMessage) => void;
  updateMessage?: (
    charId: string,
    msgId: string,
    updater: (msg: LocalMessage) => LocalMessage,
  ) => void;
  truncateThreadAfter?: (charId: string, msgId: string) => void;
  regenerateFrom: (charId: string, msgId: string) => void;
  onCrisis: () => void;
  onStatusNote?: (note: string) => void;
  requestFailedText: string;
  personaBlock?: string;
  visionImages?: VisionImageInput[];
  visionCapable?: boolean;
  onAssistantReply?: (text: string, reasoning: string) => void;
}

export function settleReply(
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

export function prepareContext(
  char: LocalCharacter,
  history: LocalMessage[],
  opts: SessionOpts,
  charsPerToken: number,
  overrideVisionImages?: VisionImageInput[],
): {
  preparedMessages?: Array<DirectChatMessage | Record<string, unknown>>;
  estimatedChars: number;
} {
  try {
    const assembled = buildAssembledContext({
      character: char,
      history,
      provider: opts.provider,
      persona: opts.personaBlock,
      charsPerToken,
    });
    const estimatedChars = assembled.messages.reduce(
      (sum, m) => sum + m.content.length,
      0,
    );
    const visionList = overrideVisionImages ?? opts.visionImages ?? [];
    if (
      visionList.length > 0 &&
      opts.visionCapable &&
      opts.provider.kind !== "airunner"
    ) {
      const usable = history.filter(
        (m) => !m.deletedAt && !m.error && messageTextOf(m).trim(),
      );
      const budgeted = usable.slice(assembled.droppedMessages);
      const systems = assembled.messages.filter((m) => m.role === "system");
      const tail = buildChatMessages("", "", budgeted, visionList, true, false);
      return { preparedMessages: [...systems, ...tail], estimatedChars };
    }
    return { preparedMessages: assembled.messages, estimatedChars };
  } catch {
    return { preparedMessages: undefined, estimatedChars: 0 };
  }
}
