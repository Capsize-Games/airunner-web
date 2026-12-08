import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import {
  addFact,
  deleteFact,
  listFacts,
  setFactPinned,
  updateFactText,
  type MemoryFact,
} from "../../local_workspace/memory";
import styles from "./LocalChatWorkspace.module.css";

interface Props {
  characterId: string;
  characterName: string;
  onClose: () => void;
}

export default function MemoryPanel({ characterId, characterName, onClose }: Props) {
  const { t } = useTranslation();
  const [facts, setFacts] = useState<MemoryFact[]>([]);
  const [draft, setDraft] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editText, setEditText] = useState("");
  const [error, setError] = useState<string | null>(null);

  const refresh = () => setFacts(listFacts(characterId));

  useEffect(() => {
    refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [characterId]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const runAction = (action: () => void) => {
    setError(null);
    try {
      action();
      refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : t("localChat.memory.add_failed"));
    }
  };

  const handleAdd = () => {
    runAction(() => {
      addFact(characterId, draft);
      setDraft("");
    });
  };

  const handleSaveEdit = () => {
    if (!editingId) return;
    runAction(() => {
      updateFactText(editingId, editText);
      setEditingId(null);
      setEditText("");
    });
  };

  return (
    <div
      className={styles.modalBackdrop}
      role="dialog"
      aria-modal="true"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className={styles.modalCard} onClick={(e) => e.stopPropagation()}>
        <h2 className={styles.modalTitle}>
          {t("localChat.memory.title", { name: characterName })}
        </h2>
        <p className={styles.modalDesc}>{t("localChat.memory.desc")}</p>

        <label className={styles.field}>
          <span>{t("localChat.memory.add_label")}</span>
          <div style={{ display: "flex", gap: 6 }}>
            <input
              className={styles.input}
              value={draft}
              placeholder={t("localChat.memory.add_placeholder")}
              onChange={(e) => setDraft(e.target.value)}
            />
            <button
              type="button"
              className={styles.sendBtn}
              disabled={!draft.trim()}
              onClick={handleAdd}
            >
              {t("localChat.memory.add_btn")}
            </button>
          </div>
        </label>

        {error && (
          <p role="alert" style={{ fontSize: 13, color: "#fca5a5" }}>
            {error}
          </p>
        )}

        {facts.length === 0 ? (
          <p className={styles.modalDesc}>{t("localChat.memory.empty")}</p>
        ) : (
          <ul style={{ listStyle: "none", padding: 0, display: "grid", gap: 8 }}>
            {facts.map((fact) => (
              <li
                key={fact.id}
                style={{
                  border: "1px solid rgba(255,255,255,0.12)",
                  borderRadius: 8,
                  padding: 8,
                }}
              >
                {editingId === fact.id ? (
                  <div style={{ display: "grid", gap: 6 }}>
                    <input
                      className={styles.input}
                      value={editText}
                      onChange={(e) => setEditText(e.target.value)}
                    />
                    <div style={{ display: "flex", gap: 6 }}>
                      <button
                        type="button"
                        className={styles.sendBtn}
                        onClick={handleSaveEdit}
                      >
                        {t("localChat.memory.save_btn")}
                      </button>
                      <button
                        type="button"
                        className={styles.ghostBtn}
                        onClick={() => setEditingId(null)}
                      >
                        {t("localChat.memory.cancel_btn")}
                      </button>
                    </div>
                  </div>
                ) : (
                  <div style={{ display: "grid", gap: 6 }}>
                    <span>{fact.text}</span>
                    <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                      <button
                        type="button"
                        className={styles.ghostBtn}
                        onClick={() => runAction(() => setFactPinned(fact.id, !fact.pinned))}
                      >
                        {fact.pinned
                          ? t("localChat.memory.unpin_btn")
                          : t("localChat.memory.pin_btn")}
                      </button>
                      <button
                        type="button"
                        className={styles.ghostBtn}
                        onClick={() => {
                          setEditingId(fact.id);
                          setEditText(fact.text);
                        }}
                      >
                        {t("localChat.memory.edit_btn")}
                      </button>
                      <button
                        type="button"
                        className={`${styles.ghostBtn} ${styles.dangerBtn}`}
                        onClick={() => runAction(() => deleteFact(fact.id))}
                      >
                        {t("localChat.memory.delete_btn")}
                      </button>
                    </div>
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}

        <div className={styles.modalFooter}>
          <button type="button" className={styles.ghostBtn} onClick={onClose}>
            {t("localChat.memory.close_btn")}
          </button>
        </div>
      </div>
    </div>
  );
}
