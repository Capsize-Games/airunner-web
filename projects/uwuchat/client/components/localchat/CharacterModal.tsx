import { useState } from "react";
import { CHARACTER_ACCENTS } from "../../local_workspace/defaults";
import type { LocalCharacter } from "../../local_workspace/types";
import styles from "./LocalChatWorkspace.module.css";

interface Props {
  editing: LocalCharacter | null;
  onClose: () => void;
  onSave: (data: Omit<LocalCharacter, "id" | "createdAt">) => void;
  onDelete?: (id: string) => void;
}

export default function CharacterModal({
  editing,
  onClose,
  onSave,
  onDelete,
}: Props) {
  const [name, setName] = useState(editing?.name ?? "");
  const [tagline, setTagline] = useState(editing?.tagline ?? "");
  const [systemPrompt, setSystemPrompt] = useState(
    editing?.systemPrompt ?? "",
  );
  const [greeting, setGreeting] = useState(editing?.greeting ?? "");
  const [accent, setAccent] = useState(
    editing?.accent ?? CHARACTER_ACCENTS[0],
  );
  const [temperature, setTemperature] = useState(editing?.temperature ?? 0.8);

  const handleSubmit = () => {
    if (!name.trim()) return;
    onSave({
      name: name.trim(),
      tagline: tagline.trim() || "Custom AI companion",
      systemPrompt:
        systemPrompt.trim() ||
        `You are ${name.trim()}, a friendly AI character for creative entertainment.`,
      greeting:
        greeting.trim() ||
        `Hi! I'm ${name.trim()}. What should we talk about today?`,
      accent,
      temperature,
    });
    onClose();
  };

  return (
    <div className={styles.modalBackdrop} role="dialog" aria-modal="true">
      <div className={styles.modalCard}>
        <h2 className={styles.modalTitle}>
          {editing ? `Edit ${editing.name}` : "Create an AI Character"}
        </h2>
        <p className={styles.modalDesc}>
          Saved locally in your browser&apos;s storage. Nothing is uploaded to
          Capsize servers.
        </p>

        <label className={styles.field}>
          <span>Name</span>
          <input
            className={styles.input}
            value={name}
            placeholder="e.g. Kestrel"
            onChange={(e) => setName(e.target.value)}
          />
        </label>

        <label className={styles.field}>
          <span>Short tagline</span>
          <input
            className={styles.input}
            value={tagline}
            placeholder="e.g. Witty tabletop RPG lorekeeper"
            onChange={(e) => setTagline(e.target.value)}
          />
        </label>

        <label className={styles.field}>
          <span>Persona instructions (system prompt)</span>
          <textarea
            className={styles.input}
            rows={4}
            value={systemPrompt}
            placeholder="Describe their voice, personality, setting, and style…"
            onChange={(e) => setSystemPrompt(e.target.value)}
          />
        </label>

        <label className={styles.field}>
          <span>Opening greeting</span>
          <textarea
            className={styles.input}
            rows={2}
            value={greeting}
            placeholder="First message shown in a fresh chat…"
            onChange={(e) => setGreeting(e.target.value)}
          />
        </label>

        <div className={styles.field}>
          <span>Avatar color</span>
          <div className={styles.chips}>
            {CHARACTER_ACCENTS.map((hex) => (
              <button
                key={hex}
                type="button"
                aria-label={`Color ${hex}`}
                onClick={() => setAccent(hex)}
                style={{
                  width: 26,
                  height: 26,
                  borderRadius: 999,
                  background: hex,
                  border:
                    accent === hex
                      ? "2px solid #fff"
                      : "2px solid transparent",
                  cursor: "pointer",
                }}
              />
            ))}
          </div>
        </div>

        <label className={styles.field}>
          <span>Creativity (temperature: {temperature.toFixed(2)})</span>
          <input
            type="range"
            min={0.1}
            max={1.4}
            step={0.05}
            value={temperature}
            onChange={(e) => setTemperature(parseFloat(e.target.value))}
          />
        </label>

        <div className={styles.modalFooter}>
          {editing && onDelete && (
            <button
              type="button"
              className={`${styles.ghostBtn} ${styles.dangerBtn}`}
              style={{ marginRight: "auto" }}
              onClick={() => {
                onDelete(editing.id);
                onClose();
              }}
            >
              Delete
            </button>
          )}
          <button type="button" className={styles.ghostBtn} onClick={onClose}>
            Cancel
          </button>
          <button
            type="button"
            className={styles.sendBtn}
            disabled={!name.trim()}
            onClick={handleSubmit}
          >
            Save Character
          </button>
        </div>
      </div>
    </div>
  );
}
