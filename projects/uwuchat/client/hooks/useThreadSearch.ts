import { useEffect, useMemo, useState } from "react";
import {
  buildThreadIndex,
  searchThread,
  visibleMessages,
} from "../local_workspace/messageOps";
import type { LocalCharacter, LocalMessage } from "../local_workspace/types";

export interface SearchHit {
  charId: string;
  id: string;
  branchId?: string | null;
}

export interface ThreadSearchOpts {
  activeBranch?: string | null;
  branches?: Record<string, string | null>;
  onSwitchBranch?: (charId: string, branchId: string | null) => void;
  includeAllBranches?: boolean;
}

export function useThreadSearch(
  characters: LocalCharacter[],
  threads: Record<string, LocalMessage[]>,
  activeCharId: string | undefined,
  onSwitchCharacter: (id: string) => void,
  opts?: ThreadSearchOpts,
) {
  const [query, setQuery] = useState("");
  const [global, setGlobal] = useState(false);
  const [pos, setPos] = useState(0);

  const branchFor = (charId: string): string | null => {
    if (charId === activeCharId && opts?.activeBranch !== undefined) {
      return opts.activeBranch;
    }
    return opts?.branches?.[charId] ?? null;
  };
  const activeBranch = activeCharId ? branchFor(activeCharId) : null;
  const searchAllBranches = Boolean(
    opts?.includeAllBranches && opts?.onSwitchBranch,
  );

  const hits: SearchHit[] = useMemo(() => {
    if (!query.trim()) return [];
    const searchOne = (charId: string, list: LocalMessage[]): SearchHit[] => {
      const scoped = searchAllBranches
        ? list.filter((m) => !m.deletedAt)
        : visibleMessages(list, branchFor(charId));
      const byId = new Map(scoped.map((m) => [m.id, m] as const));
      return searchThread(scoped, buildThreadIndex(scoped), query).map((id) => ({
        charId,
        id,
        branchId: byId.get(id)?.branchId ?? null,
      }));
    };
    if (global) {
      const out: SearchHit[] = [];
      for (const c of characters) {
        out.push(...searchOne(c.id, threads[c.id] ?? []));
      }
      return out;
    }
    return activeCharId ? searchOne(activeCharId, threads[activeCharId] ?? []) : [];
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    query,
    global,
    characters,
    threads,
    activeCharId,
    activeBranch,
    opts?.branches,
    searchAllBranches,
  ]);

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
    if (!activeHit) return;
    if (activeHit.charId && activeHit.charId !== activeCharId) {
      onSwitchCharacter(activeHit.charId);
    }
    const targetBranch = activeHit.branchId ?? null;
    if (
      opts?.onSwitchBranch &&
      activeHit.charId &&
      targetBranch !== branchFor(activeHit.charId)
    ) {
      opts.onSwitchBranch(activeHit.charId, targetBranch);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeHit, activeCharId, onSwitchCharacter]);

  useEffect(() => {
    if (!activeHit) return;
    if (activeHit.charId && activeHit.charId !== activeCharId) return;
    document
      .getElementById(`msg-${activeHit.id}`)
      ?.scrollIntoView({ behavior: "smooth", block: "center" });
  }, [activeHit, activeCharId, activeBranch]);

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
