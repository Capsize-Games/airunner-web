import LucideIcon from "../shared/LucideIcon";

export function LeftIconBar({
  showChat,
  onToggleChat,
  bottomSlot,
}: {
  showChat: boolean;
  onToggleChat: () => void;
  bottomSlot?: React.ReactNode;
}) {
  return (
    <div className="icon-bar left">
      <button
        className={showChat ? "active" : ""}
        onClick={onToggleChat}
        title="Toggle Chat"
      >
        <LucideIcon name="bot-message-square" size={18} />
        <span className="icon-bar-label">Chat</span>
      </button>

      <div className="flex-spacer" />

      {bottomSlot}
    </div>
  );
}
