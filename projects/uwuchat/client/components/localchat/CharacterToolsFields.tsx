import { useTranslation } from "react-i18next";
import type { ToolPermissions } from "../../local_workspace/types";
import styles from "./LocalChatWorkspace.module.css";

interface Props {
  permissions: ToolPermissions;
  onChange: (next: ToolPermissions) => void;
}

export default function CharacterToolsFields({ permissions, onChange }: Props) {
  const { t } = useTranslation();
  return (
    <div className={styles.field}>
      <span>{t("localChat.character.tools_label")}</span>
      <label style={{ display: "flex", gap: 8, alignItems: "center" }}>
        <input
          type="checkbox"
          checked={permissions.browserTools}
          onChange={(e) =>
            onChange({ ...permissions, browserTools: e.target.checked })
          }
        />
        <span>{t("localChat.character.tools_browser")}</span>
      </label>
      <label style={{ display: "flex", gap: 8, alignItems: "center" }}>
        <input
          type="checkbox"
          checked={permissions.codeExecution}
          onChange={(e) =>
            onChange({ ...permissions, codeExecution: e.target.checked })
          }
        />
        <span>{t("localChat.character.tools_code")}</span>
      </label>
    </div>
  );
}
