---
name: mise-en-place
description: "Autonomous backlog run: prep, then run-through."
allowed-tools: ["Read", "Edit", "Write", "Bash", "Grep", "Glob", "Agent", "Skill"]
argument-hint: "[baton-path [AND baton-path]...] [--hibernate]"
---

# Mise-en-Place — Autonomous Backlog Execution

Flight-record the backlog, then run it straight through — implicit PM authorization. From Phase 5 on, never pause to ask; stop only for a `pm_only` question (important, urgent, no clear answer; scope, direction and priority go to `coordinator:apm`, code to `coordinator:staff-eng`) or § When to Stop. Decisions are made before the run.

**Announce:** "Running /mise-en-place — flight recorder, then straight through the backlog."

## Arguments

| Trigger | Mode | Tail |
|---|---|---|
| none / no explicit hibernate phrase | Standard (default) | per-wave commit+push, no /update-docs |
| `--hibernate` / "hibernate"/"shut down"/"power off" | Hibernate | verify push, then hibernate |

Soft signals ("overnight") never authorize hibernate; never ask.

## Phase 0a: Baton Intake

`/pickup`'s auto-fire claims batons on the invocation line — **check that it did** (its bootstrap fails OPEN, so absence reads as silence). Pipe the invocation's
`additionalContext` through `python3 "${CLAUDE_PLUGIN_ROOT:-${_content_root}/coordinator}/hooks/scripts/pickup-autofire.py" --check-intake`;
exit 2 (no `batons_claimed=…, spool_open_count=N` line) is a **stop** — report it, run nothing
further. Then resolve open judgment points. Not ready → `pickup-assemble drop <path>`;
routed but coherent → keep the claim, name routed items in the Phase 1 ledger and
successor handoff. No brief → `pickup-assemble brief <path> [AND <path>]...`. Announce:
"Claimed N batons: [paths]. [M put back down: reason.]" Detail: wiki.

**Aggregate execution baton** (a baton carrying an `aggregate_execution` block): read the roll-up — `python3 "${CLAUDE_PLUGIN_ROOT:-${_content_root}/coordinator}/skills/pickup/aggregate-rollup.py" <baton>`. `FIRE` (exit 0)
fires every constituent; `PARTIAL-FIRE` (exit 1) fires the named subset, and its `excluded` and
`withheld` rows enter the Phase 1 inventory as items with a named non-terminal disposition;
`NO-FIRE` (exit 2) fires nothing — put the baton back down. **Exit 1 is a membership fact, not an
error**, and a PARTIAL-FIRE forces CONTINUANCE at Phase 6. Contract: wiki.

## Resolving the scripts this ceremony runs

These live in the doctrine repo's `setup/doe-tools/` or the engine's `coordinator/bin/` and get no settings-home launcher. Open every fence below with the fence in
`snippets/resolve-coordinator-bin.md` § CLIs with no launcher (`_content_root` does not survive between Bash calls).

## Phase 0: Readiness Gate

**Stranded-run sweep — first on a resume.** Each `state/mise-inventory/*.workflow.mjs` with no completion receipt: settled waves are landed. A run that reached review lands via
`dispatch.land_run` (`script_path`, `task_output_path`). One that died before review: same session, `resumeFromRunId`; new
session, `emit-dispatch-workflow --inventory <inv> --review-only --rows <ids> --run-base <sha>` lands its DONE rows (digest yields `terminal_commit_cli`), then re-emit the
rest with `--only-incomplete` (plan) or `--resume-from <run-id>-continuance.md` (inventory). Never hand-stage a dead run's files. `a-dead-run-strands-its-done-rows-uncommitted`.

**Certification leg — runs first, and the bypass below does not reach it.** Plan-sourced items
only; an item with no plan is not refused for it. One command runs it:
`<settings-home>/bin/mise-certify <plan>... --json` prints each plan's state, then the census; a
nonzero exit means STALE, MALFORMED or DRIFT. Two ordered legs: recompute the plan body sha against `mise_prepped_sha` (pure, spawn-free);
only if that passes, re-run each `census[].command` and diff against `result`. Fire on sha-leg
CERTIFIED with no entry-level census DRIFT; an unclosed census leg (`UNDECIDABLE` / `REFUSED` /
`UNRUNNABLE`) does not block — record it as a non-blocking Phase 1 ledger finding. STALE → re-gate (`<settings-home>/bin/mise-prep-gate <plan>`, resolved per `${CLAUDE_PLUGIN_ROOT}/snippets/resolve-coordinator-bin.md`), then re-stamp;
UNSTAMPED → gate and stamp; MALFORMED → a hand-written stamp, repair the frontmatter; census
drift → the premise moved, re-plan — unless format-only, caused by the plan's own landed rows, or benign growth: record entry and a one-line "decision still holds" reason as a Phase 1 ledger finding and fire. **Name the state** — "not certified" sends an author to the
wrong repair. A handoff can assert executability; it cannot assert a sha. States and
repairs: `coordinator/docs/wiki/lesson-triage/mise-prepped-attest.md`.

`mise-certify` also runs the seam leg over the fire set: `SEAM-REFUSED` is a named state, repaired by routing the finding and re-prepping the set. `capabilities-undeclared` blocks
here; repair is the `capabilities` frontmatter key (no re-stamp). Detail:
`coordinator/docs/wiki/lesson-triage/mise-seam-check.md`.

**Cross-certified ordering is Phase 0's.** Two certified plans writing the same path take no
`depends_on_plan` edge (a body edit voids the stamp); order comes mechanically from declared `writes:` via `plan.overlap_edges` (`{plans}`, compute-only:
`edges`, `cycles`, `uncertified`, `unreadable`); a `cycles` entry goes to `coordinator:apm`. Never a
hand-rolled scanner. See § Cross-certified ordering in `mise-seam-check.md`.

Bypass only if the invoking handoff asserts **executability** (not merely pickup-readiness) for
the named items — a stated stop condition or `deployment_state: awaiting_gate` wins. Uncertain → don't.

Otherwise, gate every item before Phase 1:

| # | Criterion |
|---|---|
| 1 | Decisions made — AC explicit/verifiable; unwritten detail is fine, an undecided fork is not |
| 2 | Downstream contracts sequenced — decided-but-unbuilt legal, undecided is not |
| 3 | Pure-executor — a Sonnet/inline executor alone can finish it |
| 4 | Footprint declarable and data-reachable at dispatch time |
| 5 | Verification mechanical — checkable, not "looks right" |

Failing item → route out with a named reason, run the rest; decline the run only if the
residue isn't coherent or routing needs a `pm_only` call.

## Phase 1: Inventory

`backlog-grind-assemble brief mise-en-place --run-id <run-id>` computes the empty-backlog judgment
point and the `d-mise-executor-dispatch-prompt-template` directive; not Phase 0.

Quote the `additionalContext`-minted run-id (`backlog-grind-assemble mint-run-id mise-en-place`
if the hook didn't fire on either entry path). **`mint-run-id` is a subcommand of
`backlog-grind-assemble`, never a CLI of its own.** Two minted run ids in context → use the first.
Capture `git rev-parse HEAD` as start SHA before dispatching.

>3 items → backgrounded Sonnet scout writes `state/mise-inventory/<run-id>.md` (frontmatter
`run_id`, `start_sha`; one row/item under a literal `## Chunk table` heading, first column named
exactly `id`, then: spec path | summary | footprint | deps | verification | complexity |
disposition), sourced from `tasks/*/todo.md`, enriched stubs,
`$ARGUMENTS`, claimed batons. `disposition` updates every wave gate: live `pending`, `queued` or `in_progress`; terminal opens with a § Phase 6 verb. ≤3 items → inline. Template: wiki.

**Chunk-table grammar** (the emitter refuses anything else, naming the row):
- `disposition`: live `pending` / `queued` / `in_progress`; withheld `routed-out: <reason>`; closed
  `already-fixed`, `landed`, `dropped`. `deferred` is refused. A row waiting on another plan in the set is `pending` (its `depends_on_plan` orders it);
  `routed-out` is only for a row leaving the set.
- `footprint`: backticked repo-relative file paths; run-time-minted filenames are ``writes_under: `dir/` ``; a bare directory or glob is refused.
- `deps`: row ids of this table, never a plan's chunk ids (a plan row expands into `<item-id>.<chunk-id>`).
- A plan needing another same-repo plan's chunk declares `depends_on_plan: [{plan, chunk,
  gate_kind}]` on its spine row; the emitter withholds the row until that chunk is `coded`. A missing plan,
  unknown chunk, `..` path or terminal non-coded predecessor stops the emit.
- The inventory lives under `<repo>/state/mise-inventory/`; one outside it is refused.
- Script over 524288 bytes: the emitter splits into whole-plan parts (`<run>-pN`); the EM fires each; `--fire` refuses a split.

## Pre-Dispatch Verification

The emitted Workflow runs it (Haiku, per item, `still-open` vs
`already-fixed` at HEAD) and drops `already-fixed` rows (`predispatch.already_done`); no EM pass.

**Falsifier integrity is the emitted Workflow's own phase, not an EM pass:** the emit reviews every plan carrying `prime_exit_criterion.falsifier` (Sonnet; verdict `SOUND` | `BROKEN` | `UNREVIEWABLE`). **`BROKEN` is advisory, never a route-out:** the plan executes, but its terminal judge may not
self-stamp `implemented` (`next_action.params.falsifier_broken`); close-out takes the re-judge route in
`coordinator/docs/wiki/reviewer-pipeline/terminal-judge.md`. Inputs: `coordinator/docs/wiki/reviewer-pipeline/falsifier-integrity.md`.

## Phase 2: Sequence and Parallelize

Max concurrency, zero overlap within a wave. Sort by dependency then size. Footprint =
write-targets from the spec (stub `touches:` overrides a cached graph; a consumer-layer
item's data source counts). Wave 1 = no deps/overlap; Wave N = depends on or
overlaps earlier. N-plan convergence, risk-flagging: wiki.

## Phase 3: Flight Recorder

`TaskCreate`: goal task (item list, tail mode); per-item task (id, spec path, wave, footprint,
verification, `pending`, empty `tried_and_abandoned`); hibernate-only tail tasks ("Verify pushes,"
"Hibernate PC").

<!-- BEGIN task-tool-availability (synced from snippets/task-tool-availability.md) -->
`TaskCreate` absent from this session's surface (`ToolSearch("select:TaskCreate")` returns nothing, or on hosts without `ToolSearch`/`TaskCreate` such as Agy)
→ fall back to `coordinator-tasks-mirror` for the same flight-recorder role; do not assume either
state without checking. When Task* is unavailable, dispatch the phases in order, waiting on each
completion notification — that is the ordering a `blockedBy` chain would otherwise express.
<!-- END task-tool-availability -->

Update `tried_and_abandoned` before any new approach; read it back after compaction.

## Phase 4: Confirm and Fire

Output, then fire:

```
## Mise-en-Place — Ready to Fire

**Items queued:** [N items] across [M waves]
**Wave 1** (parallel): [items] — file-disjoint ✓
**Wave N** (parallel): [items] — depends on Wave N-1
**Aggregate:** [FIRE | PARTIAL-FIRE, N of M plans — excluded: [plan (state)]; withheld: [plan rows]]
**Risks:** [...]  **Tail:** [standard | hibernate]  **Estimated scope:** [...]

Proceeding.
```

## Phase 5: Execute

ONE background Workflow for the whole run carries the Phase 2 DAG across every wave: executors, verifiers and the one terminal commit. No hand-dispatch, no single-wave carve-out, no worktrees. `model: 'zai-glm-5-3'` on every `agent()` whose `subagent_type` is UNPINNED, never beside a `coordinator:*` type (its pin guard refuses it). Width is the spine's DAG; admission is measured load (`dispatch_emit/admission.py :: await_admission`), not a count. Verifiers ride inside it (`provision-sidecar --agent-type <type>` where `report_type_map` is not `run-report`).

Pre-fire: primary cwd outside the target repo → `cd <abs repoRoot>` as its own Bash call. Enable the sentinel: `misc-session-and-guards autonomous-sentinel enable --mode mise-en-place`. Never hand-author the script; mint and emit:
`COORDINATOR_AGENT_TYPE_HOST=coordinator <settings-home>/bin/emit-dispatch-workflow --inventory state/mise-inventory/<run-id>.md --out state/mise-inventory/<run-id>.workflow.mjs --repo-root <abs repo> --row-budget 100`
and fire the `Workflow({scriptPath, args: {repoRoot}})` call it prints on stderr. A plan row expands into its chunk DAG in this same Workflow. The env var is not optional: omitted, every `coordinator:*` agent degrades to `general-purpose`. Tranches, limit deaths, residue, keep-alive: [execution appendix](../pipelines/mise-en-place/execute.md).

**Halt routing.** A chunk whose stop rule fires, or that returns `decision_required`, halts its
plan. Move that plan's row to `## Withheld / routed out` with the reason, then re-emit the whole
remaining set with `--only-incomplete` (default; never carve sub-runs) and resume with
`resumeFromRunId` of the same run. Across sessions, `emit-dispatch-workflow --resume-from <run-id>-continuance.md --out
<run-id>.workflow.mjs` re-emits each lane without the rows already `coded`.

`SEAM-DRIFT` at a wave boundary holds the implicated plans' rows inside the Workflow. A real gap
moves those plans to `## Withheld / routed out` with the finding and the run continues. An
intra-run gap (one a pending row of the same run declares it closes) is never routed out:
re-emit including the declaring row, or re-emit with `--only-incomplete` after it lands. Never
override it by re-emitting with `--force`; `capabilities-undeclared` holds nothing.
`coordinator/docs/wiki/lesson-triage/mise-seam-check.md`.

**Commits and green.** In code-first tranches a commit does not wait on green: proof and reds
become owed follow-ups under a named review-only pass, not a commit gate.

**Resume admitted by the classifier.** Check and allowlist edits land in their own earlier commit;
state the resume as resuming this run's own workflow (`resumeFromRunId`), never as a follow-on to a check change.

**Who commits.** When a wave settles, one `coordinator:git-commit-agent` leg commits the union of that wave's DONE rows via `ceremony.commit_v2`; the next wave does not wait, and a wave with no DONE rows emits no leg. Each landed wave commit is followed by a non-awaited `git push origin HEAD:refs/heads/<branch>` (never forced; skipped on main/master/detached HEAD). `dispatch.land_run` lands receipts, review stamps, `coded` flips and rows over 20 paths — scoped (`snippets/scoped-commit-route.md`), never `git add -A`. Ignore the Stop-hook's commit advisory mid-run.

Script-first triage; per wave:
- **Dispatch.** Mark `in_progress`. The Workflow's executor phase carries each item's spec, footprint and the executor **return** contract (`d-mise-executor-dispatch-prompt-template`) in its emitted row prompt; never a hand-rolled `Agent` call (`AN-ORPHANED-RETURN-CONTRACT-IS-A-DROPPED-ONE`).
- **Verify.** On DONE (verify via disk — DONE path + `dirty-tree-gate --terminator mise-item-done`; never trust idle-alone; never double-dispatch onto a live footprint) the verifier phase runs a Haiku verifier per item (`d-mise-haiku-verifier-dispatch`); gate on all-`PASS`. Non-PASS → re-dispatch, revert+re-plan, defer, or early-stop. Verification is scoped to the item's own declared paths (peers write concurrently), never a bare status/diff.

   **Partial wave landing.** Commit the PASSed items' footprint paths only, never the wave's union; an unlanded item returns to `pending` with `tried_and_abandoned` updated, and the wave is not announced complete. Revert residue only within its own footprint, never a bare `git checkout`/`git clean`. Verdict is CONTINUANCE.
- **Wave gate.** Verify the branch read-only; `ceremony.commit_v2` or a scoped `git commit -- <paths>` is the whole allow surface. Bookkeeping: `backlog-grind-assemble apply mise-en-place --run-id <id>` with **no** `--wave-path`. **A partial wave still commits, and the pathspec comes from the DONE reports, not the wave's declared union.** A non-`PASS` item contributes no paths and blocks nothing.

   **Peer-session commit collision**, checked before the commit: `git log <wave-dispatch-sha>..HEAD --name-only -- <this wave's footprint paths>`. Non-empty means a peer landed **inside** the footprint (not the churn in § When to Stop): re-dispatch the verifier over the merged state for the colliding items only; still-`PASS` commits, non-`PASS` routes out with the collision named. **Never revert, rebase, amend or force-push over the peer's commit.**
- **Next.** "Wave N complete ([items]). Firing wave N+1 ([items])." — never a question.

## Phase 6: Tail

Mark tasks `completed`, disable the sentinel, then: subtractive adjudication, exhaustion
check, anti-vacuity, diff freeze, inventory archival (COMPLETE only), tracker sweep.

- **Subtractive adjudication** — the terminal pass over what the review layer added, before
  the exhaustion check because its coverage feeds it. Build the revocation candidate ledger from
  **review-layer artifacts in this run's own sha range only** — Findings Ledger rows of
  reviewer sidecars, keyed `<sidecar-stem>#finding-N`, each stamped `costRank`. **The ledger is the address
  space**: sourcing it from the run diff or an executor report widens the adjudicator's authority
  silently. Empty → `NO-CANDIDATES`, no dispatch, recorded. Else one `subtractive-adjudicator` dispatch, landed
  under the seven landing rules in the wiki. Every candidate — revoked, accepted, refused,
  unadjudicated — lands in `state/mise-inventory/<run-id>-adjudication.md`; any `unadjudicated`
  makes the phase INCOMPLETE and the verdict line may not read COMPLETE.
  Enforcement detail: `coordinator/docs/wiki/test-design-discipline/subtractive-adjudication.md`.
- **Baton-claim exit check:** rerun the Phase 0a pipe with `--check-intake --exit`; exit 2
  (`zero-batons-claimed-with-open-spool`) makes the verdict line INCOMPLETE and is named in the tail summary.
- **Exhaustion check** (live disposition ledger): COMPLETE if every item terminal
  (PASSed/routed-out/already-fixed/dropped), else CONTINUANCE — wording only, tail always runs
  full. An aggregate PARTIAL-FIRE, an unlanded item from a partial wave, and an INCOMPLETE adjudication force CONTINUANCE. CONTINUANCE → `state/mise-inventory/<run-id>-continuance.md`
  naming the resume invocation, a Phase-0-bypass assertion, the wave map — committed+pushed before
  hibernating. That record IS the discharge; `/handoff` is the PM's follow-up, named in the tail summary.
- **Anti-vacuity:** scoped `git status --porcelain -- <this run's footprint paths>`, never bare
  unscoped. Non-empty → repair via the wave-commit op before freezing.
- **Review routing:** the emitted inventory script runs the review wave
  (`review-roster-fragment.md` § Required on every code-landing emit); the close does not yet read
  its receipt. Freeze: `freeze-review-diff --range "<start-sha>..HEAD" --slice-id "mise-<run-id>"`;
  name `/workstream-complete` or a review-and-cap `/handoff` in the tail summary. An aggregate baton's
  membership inherits this discharge unchanged (the obligation is keyed on the diff range).
  **The frozen diff, its `.head.sha` (`state/review-trail/`) and executor
  evidence (`.coordinator-local/plan-sidecars/`) are gitignored by design — absence from the commit is EXPECTED.** Tripwire:
  `A-GITIGNORED-DELIVERABLE-IS-INVISIBLE-TO-EVERY-COMMIT-BASED-READER`.
- **Orphan check**, on that same range and inside this phase: read
  the `.diff` § Review routing just froze (never a fresh raw diff), take the added paths (each `--- /dev/null` / `new file mode` hunk), intersect with
  the run's declared `writes:`, and ask of each whether any other file references it.
  Zero referencers → **ORPHAN-CANDIDATE**, named in the tail summary with its path. Necessary, not
  sufficient, never a correctness verdict; it gates nothing and never moves the verdict line.
- **End-of-run verification:** run every test file the cumulative diff touched, once, EM-only,
  naming each path literally. Never the repo's fast- or full-suite command; say which files you ran.
- **Tracker sweep:** final pass as per wave (wiki); commit (`--message "mise: tracker sync"`).
- **Baton disposition (whenever Phase 0a ran):** the terminal commit writes a receipt per Phase 0a baton; the tail lists each path and verdict. No receipt, or live status left, is a **defect**: report, never hand-write. Unstarted → `pickup-assemble drop <path>`; mid-stream → `/handoff`. `coordinator/docs/wiki/release-and-distribution/completion-receipts.md`.
- **Verdict line** reads exactly `COMPLETE` or `CONTINUANCE` — never a bare "done."
  The run-level verdict line MUST read exactly COMPLETE or CONTINUANCE; the word 'complete'
  may not appear as the run's disposition unless the exhaustion check passed. Item-level,
  wave-level and task-level uses of 'completed' (TaskUpdate, tracker sweep, baton
  disposition) are unaffected.
- **Composite disclaimer, once, beside the verdict.** Four instruments feed this line and each
  is honest alone: `mise_prepped_*` certifies a defect-class floor and attests nothing about
  completion; the orphan check is necessary-not-sufficient; an all-`accept` adjudication is a
  null result; the seam check reads declared paths and capabilities, not behaviour. Print the
  composition:
  `COMPLETE — entry floor certified, no orphan found, nothing revoked, seam check clean. None of
  the four is a correctness verdict.`

**Close:** scoped footprint clean, commit residue, report the verdict, discharge review routing.
Hibernate additionally verifies+pushes (never on push failure), pushes the CONTINUANCE record first if any, then `shutdown /h` / `systemctl hibernate`.

Never merge to main; never worktrees.

## When to Stop

**Do NOT stop for:** routine fixable errors; minor ambiguity (make the call, note it); a hard item; wanting to "check in"; **agent recovery** (rate-limited/crashed agents, auth failures, a stalled executor's uncommitted disk state, missing subsystem registrations — re-dispatch, audit disk, finish; recovery IS the authorized work); **concurrent-session churn** outside the footprint (closed per `snippets/scoped-commit-route.md`).

Context exhaustion with backlog remaining is non-failure:
run the full Phase 6 tail, take CONTINUANCE.

**Stop when the usage-limit advisory has fired.** Fire nothing new, let in-flight fires land, run
the Phase 6 tail and take CONTINUANCE with the reset time in the baton's next steps. An
agent's rate-limit error is recovered; the account advisory ends the run. It fires at 95% of the
5-hour window or 98% of the 7-day window (thresholds in `usage_pause`),
`A-DRIVER-PAST-ITS-USAGE-THRESHOLD-FIRES-NOTHING-NEW`.

| Situation | Action |
|---|---|
| Ambiguous spec / scope far larger / breaking change / 2+ workaround pattern / structural verification failure | Stop early: commit current work, update tasks/plan status, verify pushed, hibernate anyway if invoked |
| Fixable verification error | Fix and continue |
| Executor BLOCKED | Spec-fixable → update+re-dispatch; architectural → stop early |
| Executor wrote outside its footprint | Reconcile and record: read the report's `Beyond brief:`, keep a write that is sound, re-analyze overlap for later waves; revert only a write onto a peer's declared path |
| Peer commit landed INSIDE this wave's footprint | Per the wave-gate collision check; never revert the peer's commit |
| Wave landed partially | Per § Partial wave landing; verdict is CONTINUANCE |
| Push fails before hibernate | Do NOT hibernate — stop and report |
| Compacted mid-run | Re-orient via TaskList/TaskGet; check `tried_and_abandoned`; resume `in_progress` |

## Relationship to Other Commands

`/fire-and-forget` is a separate ceremony and does not enter this body; the engine vocabulary here (sentinel mode, the `mint-run-id`/`brief` cadence,
`handoff.schema.json`'s cadence key) stays `mise-en-place`.

`/update-docs`, `/workday-complete`, `/merging-to-main` are PM-run afterward, never auto-invoked.
`/autonomous` governs the unattended posture; the sentinel's `--mode mise-en-place` distinguishes the two.
`pipelines/mise-en-place/PIPELINE.md` carries this sequence at greater depth, where shipped.
