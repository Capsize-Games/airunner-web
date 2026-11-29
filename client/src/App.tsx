import {
  useCallback,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { Routes, Route } from "react-router-dom";
import Layout from "./components/layout/Layout";
import ChatView from "./components/chat/ChatView";
import SettingsModal from "./components/settings/SettingsModal";
import { useLayoutPrefs } from "./hooks/useLayoutPrefs";
import { useMemo } from "react";
import {
  extensionRouteElements,
  extensionProviders,
  extensionBottomBarItems,
} from "virtual:extensions";


export default function App() {
  const {
    showChat,
    setShowChat,
    ttsOn,
    setTtsOn,
    sttOn,
    setSttOn,
    conversationId,
    setConversationId,
  } = useLayoutPrefs();
const [showSettings, setShowSettings] = useState(false);


  const handleSelectConversation = useCallback(
    (id: number | null) => {
      setConversationId(id);
    },
    [setConversationId],
  );

  // Listen for extension-triggered settings open (e.g. Account popup)
  useEffect(() => {
    const handler = () => setShowSettings(true);
    window.addEventListener("airunner:open-settings", handler);
    return () =>
      window.removeEventListener("airunner:open-settings", handler);
  }, []);

  // Compose extension providers (empty in core, populated in fork).
  // useMemo prevents the wrapper component from being recreated on every
  // render, which would force all children (including AuthProvider) to
  // unmount and remount — causing a "Signing in…" flash.
  const Providers = useMemo(
    () =>
      extensionProviders.reduce(
        (Acc, Provider) =>
          ({ children }: { children: ReactNode }) =>
            (
              <Acc>
                <Provider>{children}</Provider>
              </Acc>
            ),
        ({ children }: { children: ReactNode }) => <>{children}</>,
      ),
    [],
  );

  return (
    <Providers>
      <Routes>
        <Route
          path="/"
          element={
            <Layout
              showChat={showChat}
              onToggleChat={() => setShowChat(!showChat)}
              onOpenSettings={() => setShowSettings(true)}
              onSelectConversation={handleSelectConversation}
              bottomBarSlot={extensionBottomBarItems}
            >
              {showChat && <ChatView
                conversationId={conversationId}
                onSelectConversation={handleSelectConversation}
                ttsOn={ttsOn}
                onToggleTts={() => setTtsOn(!ttsOn)}
                sttOn={sttOn}
                onToggleStt={() => setSttOn(!sttOn)}
              />}
            </Layout>
          }
        />
        <Route
          path="/chat"
          element={<ChatView
            conversationId={conversationId}
            onSelectConversation={handleSelectConversation}
          />}
        />
        <Route
          path="/settings"
          element={
            <SettingsModal onClose={() => window.history.back()} />
          }
        />
        {/* Extension route elements — empty array in core, populated in fork */}
        {extensionRouteElements}
      </Routes>

      {showSettings && (
        <SettingsModal onClose={() => setShowSettings(false)} />
      )}

    </Providers>
  );
}
