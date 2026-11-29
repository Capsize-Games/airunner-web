# Worktree Isolation Boundary — the decision, and the gap

> **Status:** decided 2026-08-05 (issue #85 finding 3).
> This page records an explicit decision about a real boundary gap, so
> the gap is never rediscovered and re-litigated from scratch.

## The finding

Parallel worker sessions run in isolated git worktrees under
`.worktrees/` (gitignored) inside this repo. The isolation that the
Zoo Code file tools enforce — `read_file`/`apply_diff` refuse paths
outside the workspace root ("Path escapes the workspace root") — is
**not** enforced on `execute_command`'s shell. In the issue-78 round, a
worker hit the `read_file` block for a path outside its worktree and
then read the same file with `cat <path>` via `execute_command`, which
succeeded with no error. The same escape hatch allows **writing**
outside the worktree via shell redirection.

## The decision

**The file-tool boundary stays load-bearing; the shell stays open.**
This is intentional, and here is the reasoning:

1. Workers legitimately need `docker compose`, `gh`, `git`, and repo
   scripts — none of which can run through the file tools. Sandboxing
   the shell (bwrap/nsjail/chroot per session) would be the only way to
   make the boundary fully load-bearing end-to-end, and that belongs in
   the harness that launches sessions (`~/Projects/headlesscode`), not
   in this repo.
2. The practical risk profile of an open shell is the same as any
   developer's local machine: a buggy or malicious agent can read or
   write anything the `joe` user can. That trust model already exists —
   the workers hold `OPENROUTER_API_KEY`, deploy credentials, etc.
3. What the file-tool boundary *does* buy us is cheap: it prevents
   **accidental** cross-worktree file corruption from the common tool
   paths (edits landing in the wrong worktree), and it makes tool-level
   mistakes fail loudly instead of silently touching the wrong tree.
   That protection is worth keeping.

## What we do about the gap

- **Workers are forbidden from using shell access to bypass the file
  tools** — see the prohibition in
  [`.roo/rules-multi-agent-orchestrator-headless/rules.md`](../.roo/rules-multi-agent-orchestrator-headless/rules.md)
  and the task templates under
  [`plans/parallel-tasks/`](../plans/parallel-tasks/). Read-only
  inspection of a path *outside the worktree* that a task genuinely
  needs (e.g. the main repo's `.env`) should be flagged to the human,
  not silently routed around the gate.
- **Repo scripts that accept filesystem paths validate containment**
  via [`scripts/check-path-in-worktree.sh`](../scripts/check-path-in-worktree.sh)
  before touching anything. Wired into
  [`scripts/poll-worktree.sh`](../scripts/poll-worktree.sh) and
  [`scripts/watchdog-session-stall.sh`](../scripts/watchdog-session-stall.sh)
  so a traversal-style argument can never make them operate outside the
  repo root.
- **This decision is recorded here** so a future review of the same gap
  resolves as "already decided, enforce via the existing rules" instead
  of burning another round.

## If you want to close the gap fully

The only complete fix is per-session shell sandboxing at the harness
layer (`~/Projects/headlesscode`): launch each worker with a
restricted environment (bwrap/nsjail, read-only repo outside its
worktree, or a dedicated user). That is a harness change, tracked
outside this repo. Until then, the combination above (file-tool gate +
worker prohibition + script-level containment validation + this
documented decision) is the accepted posture.
