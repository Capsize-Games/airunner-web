import { useState, useRef, useEffect, useCallback } from "react";
import type { ChatPanel } from "../components/chat/types";

export function useChatPopupPanel<TPanel extends string | null = ChatPanel>() {
  const [openPanel, setOpenPanel] = useState<TPanel>(null as TPanel);
  const [popupAnchor, setPopupAnchor] = useState<{
    left: number;
    bottom: number;
    width: number;
    height: number;
  } | null>(null);
  const inputAreaRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!openPanel) return;
    if (inputAreaRef.current) {
      const rect = inputAreaRef.current.getBoundingClientRect();
      setPopupAnchor({
        left: rect.left,
        bottom: window.innerHeight - rect.top,
        width: rect.width,
        height: Math.min(480, rect.bottom - 74),
      });
    }
  }, [openPanel]);

  useEffect(() => {
    if (!openPanel) return;
    const handler = (e: MouseEvent) => {
      const target = e.target as Node;
      const insideInputArea = inputAreaRef.current?.contains(target);
      const insidePopup = document
        .getElementById("chat-panel-popup")
        ?.contains(target);
      if (!insideInputArea && !insidePopup) setOpenPanel(null as TPanel);
    };
    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, [openPanel]);

  useEffect(() => {
    const handler = () => setOpenPanel(null as TPanel);
    window.addEventListener("chat-picker-opened", handler);
    return () => window.removeEventListener("chat-picker-opened", handler);
  }, []);

  const togglePanel = useCallback((panel: NonNullable<TPanel>) => {
    setOpenPanel((prev) => (prev === panel ? null : panel) as TPanel);
  }, []);

  return { openPanel, popupAnchor, setOpenPanel, togglePanel, inputAreaRef };
}
