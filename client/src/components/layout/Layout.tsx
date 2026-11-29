// ── Layout ──────────────────────────────────────────────────────────────
import {
  type ReactNode,
  useCallback,
  useEffect,
} from "react";
import DownloadTray from "../downloads/DownloadTray";
import TopBar from "./TopBar";
import { LeftIconBar } from "./IconBar";
import WelcomeScreen from "./WelcomeScreen";
import FooterStats from "./FooterStats";
import LiveIndicator from "./LiveIndicator";
import { EdgeOnly } from "../../context/DeploymentContext";
import { useMenuAction } from "./action-menu-bar/events";
import styles from "./Layout.module.css";

interface LayoutProps {
  children: ReactNode;
  showChat: boolean;
  onToggleChat: () => void;
  onOpenSettings: () => void;
  onSelectConversation: (id: number | null) => void;
  bottomBarSlot?: React.ReactNode;
}

export default function Layout({
  children,
  showChat,
  onToggleChat,
  bottomBarSlot,
}: LayoutProps) {
  // ── Respond to action-menu events ──────────────────────────────────
  useMenuAction(
    useCallback(
      (action) => {
        switch (action.type) {
          case "view:toggle-chat":
            onToggleChat();
            break;
        }
      },
      [onToggleChat],
    ),
  );

  // Sync layout panel state back to the action menu bar
  useEffect(() => {
    window.dispatchEvent(
      new CustomEvent("airunner:layout-state", {
        detail: { showChat },
      }),
    );
  }, [showChat]);

  return (
    <div className="app-shell">
      <TopBar />

      <div className="main-row">
        <LeftIconBar
          showChat={showChat}
          onToggleChat={onToggleChat}
          bottomSlot={bottomBarSlot}
        />

        {/* ── Panels container ── */}
        <div
          className="flex-grow-1 d-flex overflow-hidden min-w-0"
        >
          {/* Chat */}
          {showChat && (
            <div className={"chat-panel " + styles.chatPanelAlone}>
              {children}
            </div>
          )}

          {/* Welcome screen */}
          {!showChat && (
            <WelcomeScreen onOpenChat={onToggleChat} />
          )}
        </div>
      </div>

      <DownloadTray />

      <div
        className={"footer-bar d-flex justify-content-between align-items-center " + styles.footerBar}
      >
        <span>
          &copy; {new Date().getFullYear()} Capsize
          LLC &mdash; All rights reserved.
        </span>
        <div
          className={"d-flex align-items-center " + styles.footerRight}
        >
          <EdgeOnly>
            <FooterStats />
          </EdgeOnly>
          <LiveIndicator />
        </div>
      </div>
    </div>
  );
}
