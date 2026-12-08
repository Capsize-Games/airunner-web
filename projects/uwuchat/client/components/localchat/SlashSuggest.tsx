import { useTranslation } from "react-i18next";
import { suggestSlashCommands } from "../../local_workspace/tools";

interface Props {
  draft: string;
  onPick: (hint: string) => void;
}

export default function SlashSuggest({ draft, onPick }: Props) {
  const { t } = useTranslation();
  if (!draft.startsWith("/") || draft.includes(" ")) return null;
  const matches = suggestSlashCommands(draft);
  if (!matches.length) {
    return (
      <div role="status" aria-live="polite">
        {t("localChat.commands.unknown_hint")}
      </div>
    );
  }
  return (
    <ul role="listbox" aria-label={t("localChat.commands.list_label")}>
      {matches.map((d) => (
        <li key={d.name} role="option" aria-selected={false}>
          <button type="button" onClick={() => onPick(`${d.hint} `)}>
            {d.hint}
          </button>
        </li>
      ))}
    </ul>
  );
}
