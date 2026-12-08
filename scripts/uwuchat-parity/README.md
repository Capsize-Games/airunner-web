# UwUChat provider x capability parity harness (issue #25)

Verifies product capabilities per provider; it does not build them.
Matrix rows come from issues #15-#24 and #29; this harness only
records pass / fail / not-run-with-reason with evidence.

## Run

```sh
cd scripts/uwuchat-parity
npm install
npm test          # offline Vitest: matrix + gates + copy logic
npm run smoke     # live probes -> results/latest.json + MATRIX.md
npm run check     # gates + public-copy-vs-matrix
sh run_matrix.sh  # all three, exit 1 on any failure
```

Output `results/latest.json` is the evidence behind
`wiki/uwuchat-roadmap.md` milestone updates. Commit it with the run.

## Providers and rows

Providers: OpenRouter BYOK, AIRunner Local (`127.0.0.1:8080`),
Ollama (`127.0.0.1:11434`), Local Node (`127.0.0.1:8188`).
Capabilities: send-stream, reasoning-trace, memory-recall,
image-generate, attachment-vision, voice-roundtrip, tool-search,
export-import-merge, node-pairing, delta-sync, dek-unlock-recovery.

Each row is `pass`, `fail` (with the real error), or
`not-run (reason)`. A stopped backend turns exactly its rows red;
OpenRouter rows without `UWUCHAT_PARITY_OPENROUTER_KEY` are not-run.

## Gates

Egress inventory, 16-locale key completeness (`en,de,es,id,ja,ko,pt,fr,it,nl,ru,zh,ar,hi,tr,pl`),
Safari 15 build target + no-lookbehind. Fails loudly on violations.

## Copy rule

Landing/settings copy may claim a capability only with a passing
row (`check_public_copy.mjs` enforces it against `latest.json`).

## Non-vacuity proof

Point the harness at a stub endpoint and watch rows flip: with no
servers up, local rows fail with connection errors; with a stub
serving `/v1/models`, those rows pass. Recorded in the issue.
