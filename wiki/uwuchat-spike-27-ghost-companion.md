# Ghost Companion Spike Report (issue #27)

Date: 2026-12-08. Status: spike complete, owner visual gate pending.
No rig was authored and no captures were taken in this spike: rig
authoring (2D or 3D) and on-device review need the owner's machine
and Blender asset work, which this environment cannot do. This
report records the comparison, the measured piece, the
transparent-surface verdict from inspected code, and the exact
gate that remains. No spike code ships in the installed companion.

Related: [roadmap](uwuchat-roadmap.md) (§Future animated ghost
companion, three-layer Intent/Performance/Rendering model).

## 1. 2D vs 3D comparison (evidence, no rigs built)

| Attribute | Rigged 2D | Stylized 3D (glTF/GLB) |
|---|---|---|
| Asset path | Deformable body + facial controls over the existing ghost PNG lineage | Blender-authored skeleton + morph targets, exported glTF/GLB |
| Runtime fit | Existing Qt WebEngine transcript stack; no new renderer | New GPU renderer inside the desktop client; framework/eval before adoption |
| Authoring cost | Lower: one rig, painted controls | Higher: model, skin, morph targets, motion tuning |
| Visual ceiling | Bounded by painted angles; strong for a mascot companion | Full rotation, depth, lighting; closer to the Loki-clock reference |
| Procedural fit | Springs drive 2D control points well | Same controllers drive bones/morph weights; more targets to tune |
| Risk | Underwhelms if the owner wants true depth | Over-builds if 2D acting would have sufficed |

Both paths use the roadmap's three-layer model (Intent events,
procedural Performance controllers, frame-rate Rendering) with
no per-frame LLM calls — that constraint is architecture, not a
per-rig decision, and holds either way.

Recommendation (reversible): prototype the **rigged 2D first**.
It reuses the shipped ghost asset, needs no new renderer, and
proves the Performance layer (the actual risk: procedural acting
quality) before any 3D authoring spend. If 2D acting fails the
owner's visual standard, the same intent script and controllers
transfer to a 3D rig. Owner selects or rejects at the gate (§4).

## 2. Measured piece: Performance-layer math

The roadmap's risk is continuous procedural performance, not
rendering. Measured the core operation — one damped-spring
integration frame over 24 control channels (eyes, gaze, body,
trailing silhouette) at 120 Hz — via `timeit` in the project
container:

- **4.57 us per frame** (24 channels, container host CPU).

At ~0.05% of an 8.3 ms 120 Hz budget, spring math is not the
bottleneck on any plausible device. This says nothing about
GPU render cost, which stays unmeasured until a rig exists on
the target machine. Reduced-motion mode and paused rendering
when hidden/disabled remain requirements for either rig, to be
proven against the real renderer at implementation time.

## 3. Transparent-surface verdict: flags present, proof pending

Inspected evidence (read, not inferred):

- `projects/uwuchat/desktop_companion/src/uwuchat_companion/bubble.py`
  (the collapsed companion launcher, 72x72) sets
  `Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint`,
  `WA_TranslucentBackground`, and a transparent stylesheet.
- The ghost asset
  (`src/uwuchat_companion/uwuchat-ghost.png`) is 1254x1254
  **RGBA** — image alpha is present, so PNG alpha is excluded
  as the cause.
- The 2026-10-04 black square was observed against this flag
  combination, so the code requests translucency but the target
  desktop never proved compositor alpha.

Verdict: **not passed; blocker named precisely.** The remaining
test is on-device: show the collapsed bubble over varied
backgrounds and confirm no rectangular backdrop. If black
persists, the debug ladder is: (1) Qt platform plugin visual
(xcb without composite/RGBA visual), (2) missing
`WA_NoSystemBackground`/mask on the bubble, (3) Wayland
compositor treatment of `Qt.Tool` windows — in that order. The
tray icon stays a separate OS behavior regardless.

## 4. Owner visual gate (the pending decision)

1. Review §1 and select rigged 2D first, 3D first, or neither.
2. Run the transparent-surface test on the target desktop and
   record pass/fail with compositor details.
3. Only then file implementation issues: rig authoring, intent
   script + state machine (idle/listening/thinking/speaking +
   happy/curious/concerned/surprised/resting, damped
   transitions, viseme timing from TTS with interruption),
   budgets on the modest device, reduced-motion and
   pause-when-hidden behavior.

Out of scope per the issue: production performance system,
desktop awareness inputs, replacing the desktop client
framework. The installed companion is untouched by this spike.
