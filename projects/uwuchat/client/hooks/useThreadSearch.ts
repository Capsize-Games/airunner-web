import { useEffect, useMemo, useState } from "react";
import {
  buildThreadIndex,
  searchThread,
} from "../local_workspace/messageOps";
import type {
  LocalCharacter,
  LocalMessage,
} from "../local_workspace/types";

export interface SearchHit {
  charId: string;
  id: string;
}

export function useThreadSearch(
  characters: LocalCharacter[],
  threads: Record<string, LocalMessage[]>,
  activeCharId: string | undefined,
  onSwitchCharacter: (id: string) => void,
) {
  const [query, setQuery] = useState("");
  const [global, setGlobal] = useState(false);
  const [pos, setPos] = useState(0);

  const hits: SearchHit[] = useMemo(() => {
    if (!query.trim()) return [];
    if (global) {
      const out: SearchHit[] = [];
      for (const c of characters) {
        const list = threads[c.id] ?? [];
        for (const id of searchThread(list, buildThreadIndex(list), query)) {
          out.push({ charId: c.id, id });
        }
      }
      return out;
    }
    const list = (activeCharId ? (threads[activeCharId] ?? []) : []);
    return searchThread(list, buildThreadIndex(list), query).map((id) => ({
      charId: activeCharId ?? "",
      id,
    }));
  }, [query, global, characters, threads, activeCharId]);

  const activeHit = hits.length ? hits[pos % hits.length] : null;

  const setQueryReset = (v: string) => {
    setQuery(v);
    setPos(0);
  };

  const setGlobalReset = (v: boolean) => {
    setGlobal(v);
    setPos(0);
  };

  const jump = (dir: 1 | -1) => {
    if (!hits.length) return;
    setPos((p) => (p + dir + hits.length) % hits.length);
  };

  const close = () => {
    setQuery("");
    setPos(0);
  };

  useEffect(() => {
    if (activeHit && activeHit.charId && activeHit.charId !== activeCharId) {
      onSwitchCharacter(activeHit.charId);
    }
  }, [activeHit, activeCharId, onSwitchCharacter]);

  useEffect(() => {
    if (!activeHit) return;
    document
      .getElementById(`msg-${activeHit.id}`)
      ?.scrollIntoView({ behavior: "smooth", block: "center" });
  }, [activeHit]);

  return {
    query,
    setQuery: setQueryReset,
    global,
    setGlobal: setGlobalReset,
    hits,
    pos,
    activeHit,
    jump,
    close,
  };
}
