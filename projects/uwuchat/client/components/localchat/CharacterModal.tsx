import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { useAvatarUrl } from "../../hooks/useAvatarUrl";
import {
  canProcessImages,
  cropSquareResize,
  deleteAvatarBlob,
  revokeAvatarUrl,
  saveAvatarBlob,
  validateAvatarFile,
  type AvatarRejection,
} from "../../local_workspace/avatarStore";
import { CHARACTER_ACCENTS, EMPTY_TOOL_PERMISSIONS } from "../../local_workspace/defaults";
import type { ExampleDialogue, LocalCharacter, LocalProviderConfig } from "../../local_workspace/types";
import CharacterAvatarField from "./CharacterAvatarField";
import CharacterBasicFields from "./CharacterBasicFields";
import CharacterStoryFields from "./CharacterStoryFields";
import CharacterStyleFields from "./CharacterStyleFields";
import CharacterTemplatePicker from "./CharacterTemplatePicker";
import CharacterToolsFields from "./CharacterToolsFields";
import ConfirmModal from "./ConfirmModal";
import styles from "./LocalChatWorkspace.module.css";

interface Props {
  editing: LocalCharacter | null;
  provider: LocalProviderConfig;
  providerReady: boolean;
  onClose: () => void;
  onSave: (data: Omit<LocalCharacter, "id" | "createdAt">) => void;
  onDelete?: (id: string) => void;
}

interface PendingAvatar {
  blob: Blob;
  mime: string;
  previewUrl: string;
}

export default function CharacterModal(props: Props) {
  const { editing, provider, providerReady, onClose, onSave, onDelete } = props;
  const { t } = useTranslation();
  const [name, setName] = useState(editing?.name ?? "");
  const [tagline, setTagline] = useState(editing?.tagline ?? "");
  const [systemPrompt, setSystemPrompt] = useState(editing?.systemPrompt ?? "");
  const [greeting, setGreeting] = useState(editing?.greeting ?? "");
  const [accent, setAccent] = useState(editing?.accent ?? CHARACTER_ACCENTS[0]);
  const [temperature, setTemperature] = useState(editing?.temperature ?? 0.8);
  const [voiceId, setVoiceId] = useState(editing?.voiceId ?? "");
  const [avatarBlobId, setAvatarBlobId] = useState(editing?.avatarBlobId);
  const [pending, setPending] = useState<PendingAvatar | null>(null);
  const [avatarError, setAvatarError] = useState<AvatarRejection | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [dialogues, setDialogues] = useState<ExampleDialogue[]>(
    editing?.exampleDialogues ?? [],
  );
  const [lore, setLore] = useState<string[]>(editing?.lore ?? []);
  const [permissions, setPermissions] = useState(
    editing?.toolPermissions ?? { ...EMPTY_TOOL_PERMISSIONS },
  );
  const [templateIdx, setTemplateIdx] = useState(-1);
  const [saving, setSaving] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);

  const savedAvatarUrl = useAvatarUrl(avatarBlobId);
  const previewUrl = pending?.previewUrl ?? savedAvatarUrl;

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !confirmDelete) onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [confirmDelete, onClose]);

  useEffect(() => () => {
    if (pending) URL.revokeObjectURL(pending.previewUrl);
  }, [pending]);

  const handleFile = async (file: File) => {
    setAvatarError(null);
    setSubmitError(null);
    const checked = await validateAvatarFile(file);
    if (!checked.blob || !checked.mime || checked.error) {
      setAvatarError(checked.error ?? "bad_bytes");
      return;
    }
    if (pending) URL.revokeObjectURL(pending.previewUrl);
    setPending({
      blob: checked.blob,
      mime: checked.mime,
      previewUrl: URL.createObjectURL(checked.blob),
    });
  };

  const handleSubmit = async () => {
    const cleanName = name.trim();
    if (!cleanName || saving) return;
    setSaving(true);
    setSubmitError(null);
    try {
      let finalAvatarId = avatarBlobId;
      if (pending) {
        const resized = canProcessImages()
          ? await cropSquareResize(pending.blob)
          : { blob: pending.blob, mime: pending.mime };
        finalAvatarId = await saveAvatarBlob(resized);
      }
      if (editing?.avatarBlobId && editing.avatarBlobId !== finalAvatarId) {
        revokeAvatarUrl(editing.avatarBlobId);
        await deleteAvatarBlob(editing.avatarBlobId).catch(() => {});
      }
      onSave({
        name: cleanName,
        tagline: tagline.trim() || t("localChat.character.default_tagline"),
        systemPrompt:
          systemPrompt.trim() || t("localChat.character.default_prompt", { name: cleanName }),
        greeting:
          greeting.trim() || t("localChat.character.default_greeting", { name: cleanName }),
        accent,
        temperature,
        voiceId: voiceId.trim() || undefined,
        avatarBlobId: finalAvatarId,
        exampleDialogues: dialogues
          .map((d) => ({ user: d.user.trim(), assistant: d.assistant.trim() }))
          .filter((d) => d.user && d.assistant)
          .slice(0, 20),
        lore: lore.map((l) => l.trim()).filter(Boolean).slice(0, 50),
        toolPermissions: { ...permissions },
        updatedAt: new Date().toISOString(),
      });
      onClose();
    } catch (err) {
      setSubmitError(
        err instanceof Error ? err.message : t("localChat.character.avatar_err_bad_bytes"),
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className={styles.modalBackdrop} role="dialog" aria-modal="true">
      <div className={styles.modalCard}>
        <h2 className={styles.modalTitle}>
          {editing
            ? t("localChat.character.edit_title", { name: editing.name })
            : t("localChat.character.create_title")}
        </h2>
        <p className={styles.modalDesc}>{t("localChat.character.desc")}</p>

        <CharacterBasicFields
          name={name} onName={setName} tagline={tagline} onTagline={setTagline}
          systemPrompt={systemPrompt} onSystemPrompt={setSystemPrompt}
          greeting={greeting} onGreeting={setGreeting}
        />

        <CharacterAvatarField
          previewUrl={previewUrl} fallbackName={name} fallbackAccent={accent}
          hasAvatar={Boolean(pending ?? avatarBlobId)}
          error={avatarError ? t(`localChat.character.avatar_err_${avatarError}`) : null}
          onFile={(file) => void handleFile(file)}
          onRemove={() => {
            if (pending) URL.revokeObjectURL(pending.previewUrl);
            setPending(null);
            setAvatarBlobId(undefined);
            setSubmitError(null);
          }}
        />

        <CharacterTemplatePicker
          selected={templateIdx} name={name} config={provider}
          providerReady={providerReady && Boolean(name.trim())}
          onPick={(idx, preset) => {
            setTemplateIdx(idx);
            if (preset) {
              setSystemPrompt(preset.systemPrompt);
              setTagline(preset.tagline);
            }
          }}
          onGenerated={(draft) => {
            setSystemPrompt(draft.systemPrompt);
            setGreeting(draft.greeting);
          }}
        />

        <CharacterStoryFields
          dialogues={dialogues} onDialogues={setDialogues}
          lore={lore} onLore={setLore}
        />

        <CharacterToolsFields permissions={permissions} onChange={setPermissions} />

        <CharacterStyleFields
          accent={accent} onAccent={setAccent}
          temperature={temperature} onTemperature={setTemperature}
          voiceId={voiceId} onVoiceId={setVoiceId} provider={provider}
        />

        {submitError && (
          <p role="alert" style={{ fontSize: 13, color: "#fca5a5" }}>
            {submitError}
          </p>
        )}

        <div className={styles.modalFooter}>
          {editing && onDelete && (
            <button
              type="button"
              className={`${styles.ghostBtn} ${styles.dangerBtn}`}
              style={{ marginRight: "auto" }}
              onClick={() => setConfirmDelete(true)}
            >
              {t("localChat.character.delete_btn")}
            </button>
          )}
          <button type="button" className={styles.ghostBtn} onClick={onClose}>
            {t("localChat.character.cancel_btn")}
          </button>
          <button
            type="button"
            className={styles.sendBtn}
            disabled={!name.trim() || saving}
            onClick={() => void handleSubmit()}
          >
            {t("localChat.character.save_btn")}
          </button>
        </div>
      </div>

      {confirmDelete && editing && onDelete && (
        <ConfirmModal
          title={t("localChat.character.delete_confirm_title", { name: editing.name })}
          body={t("localChat.character.delete_confirm_body")}
          confirmLabel={t("localChat.character.delete_btn")}
          onCancel={() => setConfirmDelete(false)}
          onConfirm={() => {
            setConfirmDelete(false);
            onDelete(editing.id);
            onClose();
          }}
        />
      )}
    </div>
  );
}
