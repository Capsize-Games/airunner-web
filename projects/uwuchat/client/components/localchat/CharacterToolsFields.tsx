import { useTranslation } from "react-i18next";
import type { ToolPermissions } from "../../local_workspace/types";
import styles from "./LocalChatWorkspace.module.css";

interface Props {
  permissions: ToolPermissions;
  onChange: (next: ToolPermissions) => void;
}

const PERMISSION_ITEMS: Array<{ key: keyof ToolPermissions; labelKey: string }> = [
  { key: "allowNetwork", labelKey: "localChat.character.perm_network" },
  { key: "allowExec", labelKey: "localChat.character.perm_exec" },
  { key: "allowMemory", labelKey: "localChat.character.perm_memory" },
  { key: "allowImage", labelKey: "localChat.character.perm_image" },
];

export default function CharacterToolsFields({ permissions, onChange }: Props) {
  const { t } = useTranslation();
  return (
    <div className={styles.field}>
      <span>{t("localChat.character.tools_label")}</span>
      {PERMISSION_ITEMS.map(({ key, labelKey }) => (
        <label key={key} style={{ display: "flex", gap: 8, alignItems: "center" }}>
          <input
            type="checkbox"
            checked={Boolean(permissions[key])}
            onChange={(e) => onChange({ ...permissions, [key]: e.target.checked })}
          />
          <span>{t(labelKey)}</span>
        </label>
      ))}
    </div>
  );
}
