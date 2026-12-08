/**
 * Pure message-operation helpers for `/chat` (edit-with-branch,
 * tombstone delete, retry/regenerate truncation, thread search).
 *
 * Authenticated persistent companion mode stays append-only: these helpers
 * are wired only into the browser-local `/chat` workspace. Authenticated
 * mode reuses copy + read-only search parity through its own components.
 */

import { messageText } from "./types";
import type { LocalMessage } from "./types";

export const MAX_SEARCH_QUERY = 200;
export const MAX_SEARCH_RESULTS = 200;

function sameBranch(msg: LocalMessage, branch: string | null): boolean {
  return (msg.branchId ?? null) === branch;
}

/** Messages shown in the active view: branch-filtered, tombstones out. */
export function visibleMessages(
  messages: LocalMessage[],
  activeBranch: string | null,
): LocalMessage[] {
  return messages.filter(
    (m) => !m.deletedAt && sameBranch(m, activeBranch),
  );
}

export interface BranchInfo {
  id: string | null;
  messageCount: number;
}

/** Every branch present in a thread (main trunk first). */
export function listBranches(messages: LocalMessage[]): BranchInfo[] {
  const counts = new Map<string | null, number>();
  for (const m of messages) {
    if (m.deletedAt) continue;
    counts.set(m.branchId ?? null, (counts.get(m.branchId ?? null) ?? 0) + 1);
  }
  const out: BranchInfo[] = [];
  if (counts.has(null)) out.push({ id: null, messageCount: counts.get(null) ?? 0 });
  for (const [id, count] of counts) {
    if (id !== null) out.push({ id, messageCount: count });
  }
  return out;
}

/**
 * Fork every message after `anchorId` (same branch) into `forkId`.
 * The edited trunk keeps the anchor; downstream replies stay reachable
 * under the fork branch. Returns a new array.
 */
export function forkDownstream(
  messages: LocalMessage[],
  anchorId: string,
  forkId: string,
): LocalMessage[] {
  const anchor = messages.find((m) => m.id === anchorId);
  if (!anchor) return messages;
  const branch = anchor.branchId ?? null;
  const idx = messages.findIndex((m) => m.id === anchorId);
  let first = true;
  return messages.map((m, i) => {
    if (i <= idx || !sameBranch(m, branch) || m.deletedAt) return m;
    const next: LocalMessage = { ...m, branchId: forkId };
    if (first) {
      next.parentId = anchorId;
      first = false;
    }
    return next;
  });
}

/**
 * Move `fromId` and everything after it (same branch) into `forkId`.
 * Used by regenerate-from: the old reply stays reachable in the fork while
 * the trunk continues with a fresh generation.
 */
export function forkFrom(
  messages: LocalMessage[],
  fromId: string,
  forkId: string,
): LocalMessage[] {
  const anchor = messages.find((m) => m.id === fromId);
  if (!anchor) return messages;
  const branch = anchor.branchId ?? null;
  const idx = messages.findIndex((m) => m.id === fromId);
  const prev = [...messages].slice(0, idx).reverse().find((m) => sameBranch(m, branch));
  let first = true;
  return messages.map((m, i) => {
    if (i < idx || !sameBranch(m, branch)) return m;
    const next: LocalMessage = { ...m, branchId: forkId };
    if (first) {
      if (prev) next.parentId = prev.id;
      first = false;
    }
    return next;
  });
}

/** Drop every same-branch message after `anchorId` (retry/regenerate). */
export function truncateAfter(
  messages: LocalMessage[],
  anchorId: string,
): LocalMessage[] {
  const anchor = messages.find((m) => m.id === anchorId);
  if (!anchor) return messages;
  const branch = anchor.branchId ?? null;
  const idx = messages.findIndex((m) => m.id === anchorId);
  return messages.filter(
    (m, i) => i <= idx || !sameBranch(m, branch) || Boolean(m.deletedAt),
  );
}

export function tokenize(text: string): string[] {
  const tokens = text.toLowerCase().match(/[\p{L}\p{N}]+/gu);
  return tokens ? [...new Set(tokens)].slice(0, 64) : [];
}

export type ThreadIndex = Map<string, Set<string>>;

export function buildThreadIndex(
  messages: LocalMessage[],
): ThreadIndex {
  const index: ThreadIndex = new Map();
  for (const m of messages) {
    if (m.deletedAt) continue;
    for (const token of tokenize(messageText(m))) {
      let bucket = index.get(token);
      if (!bucket) {
        bucket = new Set();
        index.set(token, bucket);
      }
      bucket.add(m.id);
    }
  }
  return index;
}

/** AND-match query tokens against the index, in thread order. */
export function searchThread(
  messages: LocalMessage[],
  index: ThreadIndex,
  rawQuery: string,
): string[] {
  let query = rawQuery.slice(0, MAX_SEARCH_QUERY);
  if (
    rawQuery.length > MAX_SEARCH_QUERY &&
    /[\p{L}\p{N}]/u.test(rawQuery[MAX_SEARCH_QUERY] ?? "")
  ) {
    query = query.replace(/[\p{L}\p{N}]+$/u, "");
  }
  query = query.trim();
  if (!query) return [];
  const tokens = tokenize(query);
  if (!tokens.length) return [];
  const hits = new Set<string>();
  let first = true;
  for (const token of tokens) {
    const bucket = index.get(token);
    if (!bucket) return [];
    if (first) {
      for (const id of bucket) hits.add(id);
      first = false;
    } else {
      for (const id of [...hits]) {
        if (!bucket.has(id)) hits.delete(id);
      }
    }
    if (hits.size === 0) return [];
  }
  const order = new Map(messages.map((m, i) => [m.id, i] as const));
  return [...hits]
    .filter((id) => order.has(id))
    .sort((a, b) => (order.get(a) ?? 0) - (order.get(b) ?? 0))
    .slice(0, MAX_SEARCH_RESULTS);
}

export async function copyTextToClipboard(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // Fall through to the legacy fallback below.
  }
  try {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    document.execCommand("copy");
    document.body.removeChild(ta);
    return true;
  } catch {
    return false;
  }
}
