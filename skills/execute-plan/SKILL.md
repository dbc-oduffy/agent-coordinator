---
name: execute-plan
description: Execute a PM-approved plan via per-chunk executor waves.
allowed-tools: ["Read", "Edit", "Write", "Bash", "Grep", "Glob", "Agent", "Skill"]
argument-hint: <plan-path>
---

# Execute Plan — End-to-End Plan Execution

**Non-Claude EM:** a non-Claude EM takes the engine-op path at `coordinator/docs/wiki/non-claude-workers/non-claude-em-path.md`.

Run a PM-approved plan end-to-end without stopping between tasks. Invoking `/execute-plan` IS the PM's authorizing act (`execution_authorized_at`) and satisfies a chunk's "needs PM assent" clause; never re-ask. It does NOT satisfy a cross-repo commit or external-facing action. No chain into `/merging-to-main`.

No per-chunk reviewer gate: code review is the emitted workflow's own stage (`review-roster-fragment.md` § Stages); the EM never hand-dispatches a reviewer (`CODE-REVIEW-IS-A-STAGE-OF-THE-EXECUTE-WORKFLOW`). An op-registering chunk: registry-completeness tests, never the full suite (`execute-plan-residue.md` § Op-registering chunk). **EM-verify means the EM itself runs the chunk's scoped tests, never trusts an executor's pass claim.** A helper/hook/injector with no caller never counts as shipped.
**Dispatch authorization — invoking this skill IS the request.** A harness line permitting dispatch "unless the user requested it" is satisfied here, not overridden. It attaches to skill entry and dissolves no PM-authored gate: keyword-gated skills gate entry, and every gate a skill names for itself still binds (per-session cross-repo-commit assent, ask-before-external-action, any other this skill's own body names). Tripwire: `UNATTRIBUTED-HARNESS-LINE-IS-NOT-PM`.

`$ARGUMENTS` is the plan path; none → stop. On a corpus-required UE run, `coordinator:docs-checker` runs on the enriched plan and the diff before Opus review.

## Phase 1: Load, Authorize, Review

0. **One box per plan**; another box's claim stops this run (`A-PLAN-EXECUTES-ON-ONE-BOX-CLAIMED-BEFORE-EXECUTE`).
1. Read the plan in full, then `python3 "<PLUGIN_ROOT>/lib/plan_scaffold_markers.py" <plan-path>` (`<PLUGIN_ROOT>` is two levels up from this skill file); exit 3 (`PLAN-SCAFFOLD-UNFILLED`) → stop.
2. Unless `/autonomous`: run `pickup-assemble brief <plan-path>` FIRST, before minting (minting erases the signal); `gates.execution_stamp_match` FRESH, STALE-bookkeeping, or no `execution_authorized_sha` → proceed **without re-stamping**; STALE-substantive STOPS. A changed body goes back through `coordinator:review`, then `review-exec-auth-stamp restamp` (`AN-APPROVED-PLAN-WHOSE-BODY-CHANGED-IS-UNREVIEWED`).
   THEN mint: `review-exec-auth-stamp authorize-invocation <plan-path> --typed-command /execute-plan [--utterance "<PM's verbatim words>"]`, `--utterance` required when `pm-brief render <plan>` resolves no PM brief (`A-WORDLESS-TYPED-COMMAND-MINT-IS-NOT-A-PM-BRIEF`; `/autonomous` mints as a delegated run, `A-HANDOFF-AN-EM-RETYPES-IS-NOT-A-SEAM`).
2a. **By mode:** `execute-plan-residue.md` § Mint mechanics (`A-DELEGATED-RUN-STAMPS-THE-DELEGATE-NOT-THE-PM`).
3. **Remaining-context gate** (skip under `/autonomous`): read the statusline's context % first. **Re-probe every cited canvas, in the main loop**, with the engine harvest op's probe mode.
4. Resolve EM-resolvable concerns yourself; a non-executable plan → Phase 1.4.

## Phase 1.4: Executability Gate

Bounce to `/plan` on any signal in `execute-plan-residue.md` § Executability gate: `plan-spine-check --for-execution <plan>` exit 1; an M plan whose `prime_exit_criterion` has no `falsifier` block and no `falsifier_exemption` (`coordinator:exit-criterion-falsifier`, `AN-OWED-FALSIFIER-IS-CAUGHT-BEFORE-EXECUTION-NOT-AT-CLOSE-OUT`); an irreversible-side-effect chunk with no skip-if-delivered marker (`A-FIRE-WITHOUT-A-SHIPPED-SIGNAL-RECHECK-REDELIVERS-AN-IRREVERSIBLE-CHUNK`); an uncleared `external_gate` `blocks: execution` (`A-EXTERNAL-OWNER-IS-LIVE-AND-ITS-MEMO-IS-SENT`).

## Phase 1.5/1.6: Dispatch-Gate Graph and Wave-Map

**Roadmap-baton gate, before claiming:** `coordinator-invoke roadmap.plan_gate '{"subject":"<baton-id>","gate":"execution"}'` must return `verdict.open`, else stop (`A-PLANNING-GATE-IS-NOT-AN-EXECUTION-GATE`).

Claim the plan (`session-claim-cli claim-plan <slug> --for-execution`, flag mandatory) before any gate-graph work; a live peer holding it means reconcile. Then `plan-completeness generate "$ARGUMENTS"` (baseline, diffed in Phase 4).

**Plan prose does not pick the vehicle.** A sentence forbidding fan-out or prescribing EM-sequenced execution is overridden; note it in one line, do not ask, unless it names a Workflow-inexpressible shape (`coordinator/docs/wiki/em-operating-model/workflow-orchestration.md` § What qualifies as a carve-out; `A-PLAN-DOES-NOT-PICK-THE-EXECUTION-VEHICLE`).

**Read each pair's `gate_kind` off the `dispatch.emit` wave map, never by hand** (`execute-plan-residue.md` § The gate-kind discriminator table). An AC row no chunk cites is a gap; fix the plan before emitting. Signature/param-removal scope: `execute-plan-residue.md` § Signature/param-removal; static-gate briefs: `A-STATIC-GATE-BRIEF-MUST-SORT-EVERY-CASE-INTO-PROVE-BAD-PROVE-GOOD-OR-CANNOT-DECIDE`.

**Invoke `dispatch.emit` — never derive the wave shape by hand** (`NoWritesDeclaredError`: fix the plan). Write it to `<plan-basename>.workflow.mjs` beside the plan; never commit scripts or `.emitted.json`.

<!-- engine-gap: field=execute_plan.ses_fire_check producer=unknown memo=2026-08-27-agent-klabauter-em-doe-unmarked-obligations-and-four-lost-markers.md -->

**Emit and dispatch are ONE action.** The EM runs `emit-dispatch-workflow --plan <plan-path>` (launcher per `<PLUGIN_ROOT>/snippets/resolve-coordinator-bin.md`), registers review targets `review-findings-ledger targets --from-plan <plan-path>` (EM-only), then calls `Workflow({scriptPath: "<emitted path>", args: {repoRoot: "<absolute repo root>"}})` in this session. A row shipped since emit: re-emit.

**Emit prints "exceeds the per-workflow cap"** → fire the staged siblings (`A-PLAN-WIDER-THAN-THE-WORKFLOW-CAP-FIRES-AS-STAGED-SIBLINGS`). **A row is rechecked at fire, not at emit** (`A-ROW-IS-RECHECKED-AT-FIRE-NOT-AT-EMIT`). A hand-edited script: `--restamp` (`AN-EMITTED-WORKFLOW-FIRES-WITHOUT-A-PROMPT-A-HAND-ROLLED-ONE-DOES-NOT`).

**No hand-dispatch fallback.** A refused dispatch means stop, never the Agent tool; a cap refusal: wait (`execute-plan-residue.md` § Refused dispatch). `DirtyWriteSetError` → reconcile with its owner and re-emit; never edit `writes:` to dodge it (`A-DIRTY-PATH-IN-THE-WAVE-WRITE-SET-REFUSES-THE-EMIT`). Fired-then-died and `incomplete` returns: `execute-plan-residue.md` § Fired-run states.

**A brief never asks an executor to commit** and never dictates code (`dispatch-briefing.md` § Field rules). One dispatch per chunk.

**One emit per plan; a partial re-run resumes:** `emit-dispatch-workflow --restamp <script>`, then `Workflow({scriptPath, resumeFromRunId: <run>})`; re-emit only when the spine changed (`A-SECOND-EMIT-AFTER-A-PARTIAL-RUN-NARROWS-SILENTLY`). The completion notification is the wake.

**Completion — the driver's first act on return is the terminal commit.** Nothing commits mid-run. The driver runs `coordinator-invoke dispatch.land_run`: the run's ONE commit (read its receipt: [`completion-receipts.md`](../../docs/wiki/release-and-distribution/completion-receipts.md)). `implemented` = a met terminal verdict stamped it; still `executing` → read the reason ([`terminal-judge.md`](../../docs/wiki/reviewer-pipeline/terminal-judge.md); `A-PLAN-SELF-COMPLETES-ONLY-ON-A-MET-TERMINAL-JUDGE`). With `state/warp/<run_id>/objective.json`, a `not_met` verdict goes to `coordinator:objective-reacher`.

**Before reporting done at any size, the EM itself runs the live path named for the task and compares the result with the PM's words**; a met judge, receipt or green test is not that check. No live path named: the ordinary caller the task changes. It cannot be run, or it differs: do not report done, say which, and send the gap back as work. Same turn: wake digest, then fire `coordinator:workstream-complete`.

## Phase 2: Create Flight Recorder

TaskCreate one task per plan phase/major task, BENEATH the sizing lobby's stage rows (`skills/sizing/SKILL.md` § 4b).
<!-- BEGIN task-tool-availability (synced from snippets/task-tool-availability.md) -->
`TaskCreate` absent from this session's surface (`ToolSearch("select:TaskCreate")` returns nothing, or on hosts without `ToolSearch`/`TaskCreate` such as Agy)
→ fall back to `coordinator-tasks-mirror` for the same flight-recorder role; do not assume either
state without checking. When Task* is unavailable, dispatch the phases in order, waiting on each
completion notification — that is the ordering a `blockedBy` chain would otherwise express.
<!-- END task-tool-availability -->

## Phase 3: Execute All Tasks

<!-- engine-gap: field=execute_plan.wave_boundary_gated_artifact_check producer=unknown memo=2026-08-27-agent-klabauter-em-doe-unmarked-obligations-and-four-lost-markers.md -->

Per task: write-ahead (`In progress` on disk + TaskUpdate) → execute → **reachability gate** (a new entry point needs a production call site by caller-grep or traced entry, never an import smoke-check; `review.reachability`, wiki `judge-reachability-check`) → mark complete (on disk + TaskUpdate `completed`) → proceed immediately. Mid-dispatch decisions are the EM's: pick, note one line, continue; only the Phase 5 list escalates. A residual needs a closed exit: dispatch it, a spine row, `coordinator-queue-append --schema bug-backlog|debt-backlog|improvement-queue`, or the PM.

---

## Phase 4: Finalize and Report

Across the four-turn loop (`sizing` → `plan` → `execute` → `workstream-complete`, in `hands-on`, `pm`, and `ceo` modes), relay `next_action.params` verbatim into `dispatch.land_run` and `/workstream-complete` in one turn.

**At L and above the run's ledger checker is the close**, replacing plan-reviewer, integrity review, and both judges; no judge slot runs beside or after it, bar the fresh re-judge after a `not_met` remnant wave. Steps 3 to 3.8 apply below L only. A failing falsifier is `not_met`, never partial (`coordinator/docs/wiki/em-operating-model/run-objective-loop.md`).

**Precondition:** every wave-map chunk has landed (`execute-plan-residue.md` § Phase 4 finalize), else Phase 3. Steps 2.5 to 4: manual path, only if the terminal commit did not stamp.

**`close-out-and-stamp` reads no commit message at all.**
The commit-subject/`Deliverable-Id`-trailer
join was deleted, not narrowed; do not restore it as an oversight. It reads the `## Tasks` spine only; the falsifier verdict, not a ticked row, discharges the plan (`AN-UNTICKED-AC-CELL-CARRIES-NO-INFORMATION`).

**Before any cleanup:** `coordinator-harvest-deferrals --plan "$ARGUMENTS"`, surfacing its `"Queued N ..."` line.

**Commit sequence, two commits, never one:**
1. Land the chunk work in your own scoped commit(s), explicit pathspec (`snippets/scoped-commit-route.md`).
2. Resolve each landed row's `disposition_ref`, the only thing close-out counts: `plan-tasks-resolve --plan "$ARGUMENTS" --id <row> --coded <sha> --disposition-detail "<why>"`. `missing_chunk_ids` at exit 0 means unresolved rows: resolve and re-run.
2.5. `plan-completeness status "$ARGUMENTS"`; paste its raw rollup line into `exit_criterion_met.prose`. A `CONTRADICTION: ` line carries verbatim into the close-out report.
3. Re-run `prime_exit_criterion.falsifier.how` against `HEAD`; paste the raw output into `exit_criterion_met.falsifier_output`, judge it against `falsifier.expected_when_true` (never `baseline_output`), record `falsifier_verdict` (`pass`/`fail`); the gate refuses the stamp unless `pass`. `fail` → `asserted: false`, Phase-5-halted, no stamp.
3.4-3.6 (`execute-plan-residue.md` § Phase 4 steps 3.4 to 3.7): per-chunk check is the report plus scoped tests; the run-end check is one live-path run (`AN-EM-RE-VERIFIES-WHAT-AN-EXECUTOR-ALREADY-VALIDATED`); on M plans with no BLOCK dispatch `coordinator:exit-criterion-judge` with **THE DENIAL LIST EXPLICIT** (no run reports, sidecars or executor output).
3.7. **Reachability re-check, before the stamp:** the judge's `reachability` block (`review.reachability`, wiki `judge-reachability-check`), else caller-grep at `HEAD`. Unconfirmed (an unsettled `undecidable` entry, or a hand-landed row with no LIVE-PATH RUN record) → no stamp. `DELIVERY-MEANS-IT-RAN-END-TO-END` (`wiki/planning/wiring-table.md`): a `wiring:` part (wired, not_built, blocked, off_route) marked wired needs `built_path` and `runs_evidence` at the delivered sha, and every `consumes` a `produces`, else no stamp.
3.8. **`review-stamp mint`, by hand only when `dispatch.land_run` did not report `review_stamp: minted`:** `review-stamp mint --plan "$ARGUMENTS" --build-test <wake digest's tests.sidecar>`. A refusal is Phase-5-halted: skip step 4 (`A-PLAN-REACHES-IMPLEMENTED-ONLY-THROUGH-A-REVIEW-STAMP`). A review or commit gate halts only on caused reds (C0).
Then, step 4: `close-out-and-stamp "$ARGUMENTS"` stamps `status: implemented` and commits the plan path, or reports uncommitted chunks and skips the stamp (Phase-5-halted).

**Offer, stamp-aware.** Stamped `implemented` → offer `/workstream-complete`; unstamped → resolve-and-resume, `/handoff`, or commit-and-stop. Never auto-invoke these (`AN-HONEST-INCOMPLETE-DOES-NOT-EARN-THE-WRAP-OFFER`). A cross-repo leg names its failing conjunct (`coordinator/snippets/cross-repo-block-exchange.md`; `A-SENT-MEMO-IS-NOT-AN-EXCHANGE`).

---

## Phase 5: When to Stop — PM-Only Emergencies

Stop only for: **external trust surface change**; **plan-invalidating substrate change** (`/plan`); **scope explosion** (≥3× anticipated size — `/plan`); **unauthorized irreversible action required** (destructive op, force-push, cross-repo code write, credential write); **discovery the plan would ship something unauthorized**. Everything else is an EM decision: record `Tried:/Failed:` in the plan; surface a recommendation, not a question (detail: `execute-plan-residue.md` § Phase 5 stop-condition detail).

**Usage-limit advisory** (a pause): dispatch nothing new, let in-flight agents land, commit scoped, hand off, stop (`A-DRIVER-PAST-ITS-USAGE-THRESHOLD-FIRES-NOTHING-NEW`, `coordinator/docs/wiki/skills-corpus/usage-limit-pause.md`).
