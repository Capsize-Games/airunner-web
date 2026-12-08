import { useTranslation } from "react-i18next";
import type { BranchInfo } from "../../local_workspace/messageOps";
import type { SearchHit } from "../../hooks/useThreadSearch";
import styles from "./LocalChatWorkspace.module.css";
import LocalSearchBar from "./LocalSearchBar";

interface Props {
  showSearch: boolean;
  onToggleSearch: () => void;
  branchList: BranchInfo[];
  activeBranch: string | null;
  onSelectBranch: (branchId: string | null) => void;
  searchQuery: string;
  onQueryChange: (v: string) => void;
  searchGlobal: boolean;
  onGlobalChange: (v: boolean) => void;
  hits: SearchHit[];
  searchPos: number;
  onJump: (dir: 1 | -1) => void;
  onCloseSearch: () => void;
}

export default function LocalThreadTools(props: Props) {
  const { t } = useTranslation();
  return (
    <>
      <div className={styles.threadTools}>
        <button
          type="button"
          className={styles.ghostBtn}
          onClick={props.onToggleSearch}
          aria-expanded={props.showSearch}
        >
          {t("localChat.search.label")}
        </button>
        {props.branchList.length > 1 && (
          <span className={styles.branchBar} role="group">
            {props.branchList.map((b, i) => (
              <button
                key={b.id ?? "main"}
                type="button"
                className={styles.ghostBtn}
                disabled={(props.activeBranch ?? null) === b.id}
                onClick={() => props.onSelectBranch(b.id)}
              >
                {b.id === null
                  ? t("localChat.message.branch_main")
                  : t("localChat.message.branch", { n: i })}
              </button>
            ))}
          </span>
        )}
      </div>
      {props.showSearch && (
        <LocalSearchBar
          query={props.searchQuery}
          onQueryChange={props.onQueryChange}
          global={props.searchGlobal}
          onGlobalChange={props.onGlobalChange}
          matchCount={props.hits.length}
          activeIndex={props.hits.length ? props.searchPos % props.hits.length : 0}
          onPrev={() => props.onJump(-1)}
          onNext={() => props.onJump(1)}
          onClose={props.onCloseSearch}
        />
      )}
    </>
  );
}
