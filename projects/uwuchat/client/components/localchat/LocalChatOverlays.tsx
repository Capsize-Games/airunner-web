import { useTranslation } from "react-i18next";
import type {
  LocalCharacter,
  LocalProviderConfig,
  UserPersona,
} from "../../local_workspace/types";
import CharacterModal from "./CharacterModal";
import ConfirmModal from "./ConfirmModal";
import ConsentGateModal from "./ConsentGateModal";
import LocalPersonaModal from "./LocalPersonaModal";
import MemoryPanel from "./MemoryPanel";
import ProviderSetupModal from "./ProviderSetupModal";

interface Props {
  consentAccepted: boolean;
  onAcceptConsent: () => void;
  showProvider: boolean;
  provider: LocalProviderConfig;
  onSaveProvider: (next: LocalProviderConfig) => void;
  onCloseProvider: () => void;
  charModalOpen: boolean;
  charModalEditing: LocalCharacter | null;
  onCloseCharModal: () => void;
  onSaveCharacter: (
    editing: LocalCharacter | null,
    data: Omit<LocalCharacter, "id" | "createdAt">,
  ) => void;
  onDeleteCharacter: (id: string) => void;
  showMemory: boolean;
  activeChar: LocalCharacter | undefined;
  onCloseMemory: () => void;
  showPersona: boolean;
  persona: UserPersona;
  onSavePersona: (next: UserPersona) => void;
  onClosePersona: () => void;
  confirm: null | "wipe" | "clear";
  onConfirmWipe: () => void;
  onConfirmClear: () => void;
  onCancelConfirm: () => void;
  deleteTarget: string | null;
  onConfirmDeleteMsg: () => void;
  onCancelDeleteMsg: () => void;
}

export default function LocalChatOverlays(props: Props) {
  const { t } = useTranslation();

  return (
    <>
      {!props.consentAccepted && (
        <ConsentGateModal onAccept={props.onAcceptConsent} />
      )}
      {props.showProvider && (
        <ProviderSetupModal
          config={props.provider}
          onSave={props.onSaveProvider}
          onClose={props.onCloseProvider}
        />
      )}
      {props.charModalOpen && (
        <CharacterModal
          editing={props.charModalEditing}
          provider={props.provider}
          providerReady={
            props.provider.kind !== "openrouter" ||
            Boolean(props.provider.apiKey.trim())
          }
          onClose={props.onCloseCharModal}
          onSave={(data) => props.onSaveCharacter(props.charModalEditing, data)}
          onDelete={
            props.charModalEditing
              ? (id) => props.onDeleteCharacter(id)
              : undefined
          }
        />
      )}
      {props.showMemory && props.activeChar && (
        <MemoryPanel
          characterId={props.activeChar.id}
          characterName={props.activeChar.name}
          onClose={props.onCloseMemory}
        />
      )}
      {props.showPersona && (
        <LocalPersonaModal
          initial={props.persona}
          onSave={props.onSavePersona}
          onClose={props.onClosePersona}
        />
      )}
      {props.confirm === "wipe" && (
        <ConfirmModal
          title={t("localChat.ux.wipe_title")}
          body={t("localChat.banners.wipe_confirm")}
          confirmLabel={t("localChat.sidebar.wipe_btn")}
          onConfirm={props.onConfirmWipe}
          onCancel={props.onCancelConfirm}
        />
      )}
      {props.confirm === "clear" && (
        <ConfirmModal
          title={t("localChat.ux.clear_title")}
          body={t("localChat.ux.clear_body")}
          confirmLabel={t("localChat.header.clear_btn")}
          onConfirm={props.onConfirmClear}
          onCancel={props.onCancelConfirm}
        />
      )}
      {props.deleteTarget && (
        <ConfirmModal
          title={t("localChat.message.delete")}
          body={t("localChat.message.delete_confirm")}
          confirmLabel={t("localChat.message.delete")}
          onConfirm={props.onConfirmDeleteMsg}
          onCancel={props.onCancelDeleteMsg}
        />
      )}
    </>
  );
}
