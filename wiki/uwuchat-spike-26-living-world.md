# Living World Spike Report (issue #26)

Date: 2026-12-08. Status: spike complete, owner go/no-go pending.
No production simulation code lands from this issue. The prototype
is a gated throwaway under `projects/uwuchat/server/living_world_spike/`
(enabled only by `UWUCHAT_LIVING_WORLD_SPIKE=1`, default off) plus
18 passing tests. No always-on loop, no database writes, no model
calls, no network use.

Related: [Living World blueprint](UwUChat-Living-World-Architecture.md),
[essential-features architecture](uwuchat-essential-features-architecture.md).

## 1. What was built (throwaway)

- `world_loop.py` — `SpikeWorldLoop` tick + one BotEngine stub per
  UwU with `evaluate_should_act_stub` standing in for the
  haiku-class binary decision, capped at 2 action intents per UwU
  per tick (blueprint hard cap). Intents stay in memory; nothing
  is pushed, stored, or generated.
- `gossip.py` — Gossip Rule retrieval filter: a chunk is returned
  only when its `visible_to` set is a subset of the active
  participants. Unknown or empty visibility fails closed.
- `cost_model.py` — pure arithmetic over the blueprint §10 token
  table. Dollar cost is deliberately absent: it needs the
  operator's per-token price, which this spike does not assume.

## 2. Measured numbers (no live LLM spend)

Measured with the stub standing in for the cheap model call
(one stub call = one future haiku-class call). Simulate a full
active-tier day (5-minute cadence = 288 ticks) per UwU:

- Ticks/day/active UwU: **288** (measured loop run).
- Should-act calls/day: **288 per active UwU** → 1/5/20 UwUs:
  **288 / 1,440 / 5,760** (exact, deterministic).
- Stub act rate: **1/12 of ticks** → 24 action intents/day/UwU.
- Inner-state updates: 3/day/UwU per blueprint §10 (not per tick).
- Lazy content is paid only when read (blueprint §6); the table
  sweeps the read rate.

| Active UwUs | Should-act calls/day | Tokens/day (unread) | Tokens/day (half read) | Tokens/day (all read) |
|---|---|---|---|---|
| 1 | 288 | 29,700 | 35,700 | 41,700 |
| 5 | 1,440 | 148,500 | 178,500 | 208,500 |
| 20 | 5,760 | 594,000 | 714,000 | 834,000 |

Token mix per active UwU/day: 28,800 should-act (100 tok x 288)
+ 900 inner-state (300 tok x 3) + 0/6,000/12,000 content
(500 tok x 24 acts x read rate). Dormant tiers (§3 of the
blueprint) divide the should-act column by 72 (6-hour cadence)
or zero it (frozen); frozen return costs ~10-15 one-time calls.

Reading: the should-act column dominates. Cutting tick cadence
or gating ticks on presence moves cost more than any model swap.

## 3. Gossip Rule adversarial evidence

`test_living_world_spike_gossip.py` — 10 tests, all passing:

- Happy: self-knowledge retrievable by other UwUs; world facts
  flow inside their own context.
- Sad: a DM fact (`visible_to={user, uwuA}`) is unretrievable
  for participants `[uwuA, uwuB]` but retrievable in its own
  DM; empty participants and empty store return `[]`.
- Bad (fail-closed): `visible_to=None` and empty `visible_to`
  are withheld without crashing; a chunk whose *text* claims
  "PUBLIC ANNOUNCEMENT" but whose scope is `{user}` stays
  hidden from `[uwuA, uwuB]` (enforcement reads metadata, never
  content); filtering returns a new list and never mutates the
  caller's store.

`test_living_world_spike_loop.py` — 8 tests, all passing:
flag off (unset, empty, or any value but `"1"`) means zero ticks,
zero decisions, zero actions; enabled runs are deterministic;
the per-tick cap holds over 200 ticks x 5 UwUs; cost projections
scale linearly and an unread feed pays no content tokens.

Full run: **18 passed in 0.07s** (container `uwuchat-server:local`,
`pytest -o addopts="" -q`). `ruff check` and `ruff format` clean;
all files within the 79-column and size limits.

## 4. Open decisions for the owner

1. Tick cadence and presence model: is the 5-minute active tier
   worth ~29.7k tokens/day/UwU, or should ticks fire only on
   user presence/room observation?
2. Return-from-frozen cost and who approves the one-time
   ~10-15 call catch-up per returning UwU.
3. Whether the 30-day feed window is per-UwU or per-room, and
   what "active window" means for unobserved rooms (blueprint
   §5 says summarized, not recreated — confirm).
4. Dollar budget: name a per-day ceiling per active UwU so a
   future implementation can pick cadence from §2 backwards.

## 5. Proposed child issues (file only after a "go")

- #26a: presence-gated tick scheduler (no content generation).
- #26b: retrieval-layer Gossip filter on the real RAG path,
  ported from this spike's adversarial tests.
- #26c: lazy post-content generation at read time behind the
  existing WebSocket push protocol.
- #26d: dormancy tiers + frozen-state return arc.
- Economy/items/cards and multi-human support stay out of
  scope per the issue.

## 6. Verdict requested

Owner: go (approve §4 + file §5) or no-go (keep the blueprint
as documentation). Either way, no spike code moves to the
default path without a follow-up implementation issue.
