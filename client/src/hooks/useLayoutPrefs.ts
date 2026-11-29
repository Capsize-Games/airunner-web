import { useLocalStorage } from "./useLocalStorage";

export function useLayoutPrefs() {
  const [showChat, setShowChat] = useLocalStorage("airunner_show_chat", true);
  const [ttsOn, setTtsOn] = useLocalStorage("airunner_tts_on", false);
  const [sttOn, setSttOn] = useLocalStorage("airunner_stt_on", false);
  const [conversationId, setConversationId] = useLocalStorage<number | null>("airunner_conversation_id", null);

  return {
    showChat, setShowChat,
    ttsOn, setTtsOn,
    sttOn, setSttOn,
    conversationId, setConversationId,
  };
}
