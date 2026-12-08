import type {
  LocalCharacter,
  LocalProviderConfig,
} from "../../local_workspace/types";
import CharacterModal from "./CharacterModal";
import ConsentGateModal from "./ConsentGateModal";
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
}

export default function LocalChatOverlays(props: Props) {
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
    </>
  );
}
