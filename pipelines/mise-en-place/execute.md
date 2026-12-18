# Mise-en-Place Execution Appendix

Branch-conditional detail for `commands/mise-en-place.md` § Phase 5, which carries the mandatory spine (emit, fire, halt routing, wave steps, commits).

**Grinder defaults.** Script-first triage (Pre-Dispatch Verification and dedupe) closes rows already green at HEAD before an executor is dispatched; the EM reads 25/50/75% checkpoints of the `--row-budget 100` at its next turn; each green row lands as a scoped commit.

**Tranche step.** `depends_on_plan` dependents wait for the next run, so a set with plan-to-plan chains runs as successive tranches.
A certified set fires whole: emit the combined inventory with `--row-budget N` (N ≤ 100) and never trim it;
trimming needs a named reason recorded in the inventory. The emitter takes plans whose `depends_on_plan`
predecessors are `coded`, keeps same-path writers together, writes `<inventory>-t<N>.md` and reports
`tranche.deferred`, `skipped` and `remaining.passes_remaining`. Tranches chain with no EM decision between
them: when one lands, emit and fire the next. Until the certified set holds 0 open rows that are neither EM-owned nor
behind an external gate, no heavy diagnostic or E2E run starts unless a G-EM or PM ruling says so; finishing certified
code outranks diagnostics and one-off engine-asks.
`a-certified-mise-set-fires-whole-never-in-slices`, `a-cross-plan-mise-set-runs-as-tranches`.

**Pre-fire anchor.** `A-CD-OUT-OF-A-REPO-DISARMS-EVERY-DISPATCHED-COMMIT-FOR-THE-SESSION`: confirm the harness reports the new primary directory before firing.

**Stop-hook advisory.** A path still held dirty after the run drains, because landing it asserts what only the PM can, gets
a committed withhold record; the hook's advisory on that path is expected and is not an instruction.

**Resume admitted by the classifier.** `A-RESUME-RIDING-A-CHECK-EDIT-IS-DENIED-AS-CI-BYPASS`.

**Limit deaths.** An executor reply opening "You've hit your … limit" (plus `tool_uses=0`) is a usage-limit death, not
a chunk failure and not a halt. Do not route the plan out or re-dispatch by hand: wait for the
reset, then resume with `resumeFromRunId` (same session) or `--resume-from` (new session). `coordinator/docs/wiki/skills-corpus/usage-limit-pause.md`.

**Classifier-blocked residue.** When the auto-mode classifier denies an executor's revert of its
own mistaken files, the EM does not revert them in its place. Leave the
paths out of every commit, record them as residue in the continuance or tail record, and file a
`state/bug-backlog/` row for the PM.

**Then stay awake while it runs — on a managed-remote host, ending the turn to wait kills the
run** (the container is reclaimed on inactivity; `resumeFromRunId` is same-session-only). Hold the
turn with a keep-alive `Monitor` at the widest interval under reclaim threshold; a tick ends
the turn, no status call. Checkpoints push per row; size per `[[a-compaction-can-kill-a-background-workflow]]`
and check for a compaction kill after any `/compact`. Detail: wiki.
`a-quiet-session-gets-its-container-reclaimed-under-running-work`,
`A-COMPACTION-CAN-KILL-A-BACKGROUND-WORKFLOW`.

**The env var is not optional, and omitting it does not fail — it downgrades.** A Bash subprocess
carries neither `CLAUDE_PLUGIN_ROOT` nor a roster, so without `COORDINATOR_AGENT_TYPE_HOST=coordinator` the script degrades every `coordinator:executor`,
`git-commit-agent` and `test-runner` in the run to `general-purpose` — no do-not-commit snippet,
no pathspec discipline, no sandbox preamble — and says so in one stderr line. Assert it. Pass
`host` instead only if your roster genuinely lacks the `coordinator:*` types. In PowerShell set `$env:COORDINATOR_AGENT_TYPE_HOST = "coordinator"` first. The emitter reads the `## Chunk table` heading and its `id`
column and nothing else — both names are literal. It refuses an unrecognized disposition or a footprint naming no
backticked path — fix the record, don't work around it. Both artifacts archive with the record.
