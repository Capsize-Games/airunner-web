import { useAvatarUrl } from "../../hooks/useAvatarUrl";
import type { LocalCharacter } from "../../local_workspace/types";
import styles from "./LocalChatWorkspace.module.css";

interface Props {
  character: Pick<LocalCharacter, "name" | "accent" | "avatarBlobId">;
  label?: string;
}

export default function CharacterAvatar({ character, label }: Props) {
  const url = useAvatarUrl(character.avatarBlobId);
  if (url) {
    return (
      <img
        src={url}
        alt=""
        aria-label={label}
        className={styles.avatar}
        style={{ objectFit: "cover" }}
      />
    );
  }
  return (
    <span className={styles.avatar} style={{ background: character.accent }} aria-hidden="true">
      {character.name.slice(0, 1).toUpperCase()}
    </span>
  );
}
