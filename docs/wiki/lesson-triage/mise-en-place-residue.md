# Mise-en-Place Residue

> Rationale, worked examples, and mechanics relocated from `coordinator/commands/mise-en-place.md`
> to keep that command inside its weight band. The command body cites headings here; this page
> carries the "why," not new rules. Claim/drop/reconcile mechanics shared with `/pickup` are not
> repeated here.

## Phase 0a — baton grab, routed residue

`/mise` batons are claimed by the same `/pickup` auto-fire, same N-independent-dispositions
semantics, before the readiness gate runs. Two mise-specific wrinkles beyond plain pickup:

**Carried with routed residue** is a third disposition alongside `drop` (whole baton, claim
released) and a terminal flip (whole baton, work completed): a baton whose readiness-gate
routing still leaves a coherent run keeps its claim, runs the coherent subset, and names the
routed items. Two obligations follow: the routed items appear in the Phase 1 inventory's
`disposition` column as `routed out mid-run` with a named reason (Phase 6's exhaustion check
reads that column), and they're named per baton in the run's single successor handoff — succession
is N→1, so N carrying batons name their residue in one shared successor, never one apiece.

## Phase 0a — aggregate execution baton

An aggregate baton names several workstreams' plans and one declared next step: this run. The
roll-up is a **read**, recomputed per constituent plan at the moment it is asked
(`python3 coordinator/skills/pickup/aggregate-rollup.py <baton>`); the baton stores membership and
exclusions and never a verdict.

**Why the exit code carries the meaning.** `FIRE` exits 0, `PARTIAL-FIRE` exits 1, `NO-FIRE` exits
2, so a caller treating 0 as "everything fired" cannot read a partial fire as a completion. A
non-zero exit here is not a failed command — do not wrap the call in an error path.

**What the excluded work becomes.** Each `excluded` row enters the Phase 1 inventory as its own
item with `disposition: excluded — <state>` and the plan path, and each `withheld` row as
`withheld — rows <ids>` under its firing plan. They are **not** the same disposition as Phase 0's
routed-out items: a routed-out item leaves this run's scope with a named destination, while an
excluded constituent waits for a re-mint of the same baton. That is why they are non-terminal, and
why an aggregate PARTIAL-FIRE forces CONTINUANCE at Phase 6 rather than resolving COMPLETE with a
footnote. A footnote is what a reader skips.

**Drift rows are reportable, never actionable in-run.** The roll-up's `drift` lines mean the
baton's stored list and the recomputed read disagree. The read is always the noun. Carry the drift
lines into the tail summary and re-mint the baton afterwards; never edit the baton mid-run to
match, which converts a reportable disagreement into a silent one.

## Phase 0 — readiness gate, disqualifying patterns and routing example

Criterion 1's stamp caveat in full: a PM-authorized plan clears criterion 1 for its unforked
content on its own, but a stamp does not blanket-clear a named open decision inside it. It clears
one only when the open decision is itself decided-how-to-decide — an owning chunk named to settle
it, stated settling criteria, and a recorded obligation to write the rationale down when settled.
All three present is a bounded spec; any one absent still disqualifies.

Criterion 2's foundation-wave caveat: legal when built exactly once, sequenced first, and closed
by an explicit live gate before consumers fire (a multi-plan conductor's foundation wave and its closing gate — the gate was
a live smoke proving the mechanism reached a real consumer, not merely that files existed). What
still disqualifies: a foundation artifact whose *content* is itself an undecided decision (research
output, "a wiki page that tells later waves what to build" where the what isn't settled).
Decided-but-unbuilt is legal; undecided is not.

Disqualifying patterns: a foundation item whose output is itself an undecided decision (research
or brainstorming stubs, an unsettled reference doc — NOT a once-built gated foundation, don't
conflate); mixed agent types across planned waves; items carrying an open PM-level/architectural
fork (`Pending Review`, `Needs <reviewer>`, unresolved reviewer findings); vague/unverifiable
acceptance criteria; items requiring `manage_*` MCP tools in a live editor session.

Routing report shape:

```
## Mise-en-Place — Readiness Routing

- 2A-1 (open reviewer findings, undecided fork) — routed out of scope.
  → Route through /enrich-and-review, then /review (plans) or /review-code (code) before /mise.
- 3B-1 (research stub, output is itself the undecided decision) — routed out of scope.
  → Run as a planning task; mise the consumers afterward.
- 3A-9 (MCP-authoring stub, requires live UE editor) — not executor work, routed out of scope.
  → Dispatch interactively per docs/wiki/dispatching-parallel-agents/delegate-execution.md with the relevant domain agent.

Proceeding with the remaining N items. [name the foundation phase here, if any]
```

Genuine stop condition: residue after routing isn't a coherent run, or routing an item would
itself need a PM decision (e.g. which of two conflicting mechanisms is canonical) — surface and
stop rather than routing unilaterally.

## Phase 0 — certification leg mechanics

The predicate is a **recomputed** `mise_prepped_sha`, never the presence of `mise_prepped_by`. A
presence check accepts a certification of a document that no longer exists, and the stamp-to-fire
window is wide by construction because planning runs waves ahead of execution. Four states, four
different repairs, and the state is named in the report because "not certified" routes an author
to the wrong one: `docs/wiki/lesson-triage/mise-prepped-attest.md` § Four states, four different repairs.

**One step, two ordered legs.** The sha leg is pure and spawn-free; the census leg spawns a
process per declared `census[].command`. Running the census over a plan whose body already failed
the cheap leg spends the box re-measuring premises of a document that is no longer the certified
one — which is why the order is forced rather than chosen, and why the two are one step with one
verdict rather than two steps that can disagree.

**Scope.** Plan-sourced items only. A `tasks/*/todo.md` row or an enriched stub with no plan has
nothing to certify; refusing it would refuse the backlog this run exists to grind. Declare that in
the routing report rather than leaving the reader to infer the population.

**Not bypassable.** The Phase 0 bypass turns on a handoff *asserting executability*. A handoff can
assert that; it cannot assert a sha, because the sha is a fact about a file the handoff does not
contain. Letting the bypass reach the certification leg would make an assertion an override key,
which is the shape this gate exists to remove.

**The gate is the re-gate route, not the entry predicate.**
`<settings-home>/bin/mise-prep-gate <plan>`
writes nothing and re-runs the authoring bar; it
is what a STALE or UNSTAMPED plan needs before a re-stamp. It never runs a census command, which is
why the command is recorded on the plan rather than only its answer.

## Phase 1 — inventory part splitting and grammar

The Workflow runner refuses a script over 524288 UTF-8 bytes
(`dispatch_emit/emit.py :: _WORKFLOW_SCRIPT_BYTE_CAP`). Over the cap the emitter splits the
inventory into whole-plan parts: run ids `<run>-pN`, spines `<run>-pN.spine.md`, scripts
`<out>-pN.workflow.mjs`. The EM fires each part; `--fire` refuses a split. An inventory outside
`<repo>/state/mise-inventory/` is refused.

A same-repo plan dependency is a spine row's `depends_on_plan: [{plan, chunk, gate_kind}]`. The
emitter withholds the row, and its dependents transitively, until the named chunk is `coded`
(exclusion reason `depends_on_plan`). A missing plan, unknown chunk, `..` in the path, or a
predecessor in a terminal non-coded state raises `DanglingPlanDependencyError`. Inside one inventory
the dependent waits for the next run. When the emitter routes an inventory item out as already
landed, it flips that plan's open rows to `coded` with `disposition_ref: <HEAD>`; the spine reader
folds `done` to `coded`.

Grammar, from `dispatch_emit/inventory_mint.py`: live dispositions are the prefixes `pending`,
`queued`, `in_progress`; `routed-out`/`routed out` withholds the row and also routes out any live
row depending on it; `already-fixed`, `landed`, `dropped` are closed-satisfied; any other word,
`deferred` included, is refused by name. A footprint entry is a backticked repo-relative file; a
directory entry is refused at fire time as directory-shaped unless written ``writes_under: `dir/` ``. Relative spec paths resolve against
`<inventory>/../../..`, so an inventory outside `<repo>/state/mise-inventory/` never finds its
plans' `plan-tasks` spines.

## Phase 5 — current commit route, halts, residue

**Commit route.** When a wave settles, one `coordinator:git-commit-agent` leg commits the union of
that wave's DONE rows via `ceremony.commit_v2`. Per wave, not per row: a commit per row costs more
than it buys, and the next wave never waits on the commit (wave commits chain only among
themselves). A wave with no DONE rows emits no leg. A failed wave commit is named at run end. After
each landed wave commit, a non-awaited `git push origin HEAD:refs/heads/<branch>` (branch seen at
emit time) follows: never forced, one ref, no retry, skipped on main/master/detached HEAD, failures
named in the final log line.
The EM's `dispatch.land_run` still lands receipts, review stamps, `coded` flips,
prefix-claimed files and rows declaring over 20 paths.

**Halt routing, worked.** A plan whose chunk stop rule fired is moved to `## Withheld / routed
out` (disposition `routed-out: <reason>`); re-emitting needs `--force` because the script on disk
exists, and `resumeFromRunId` of the same run replays every finished agent from cache, so only
the unfinished plans spend tokens. Across sessions, `emit-dispatch-workflow --resume-from
<run-id>-continuance.md --out BASE.workflow.mjs` re-emits each lane without rows already `coded`;
an empty lane reports `nothing_unlanded`. Routing out also routes out any live row depending on it.

**Resume denied as "[CI Bypass]".** The classifier reads a `resumeFromRunId` call following a commit
that edits a check or allowlist as getting around CI. The edit goes in its own earlier commit; the
resume is stated as resuming the run's own workflow. Repo-local secret and boundary scanners exclude
`state/mise-inventory/`: its `*.workflow.mjs` and inventories embed plan text and trip path and
secret patterns without being source.

**Classifier-blocked residue.** The auto-mode classifier can deny an executor's revert of files it
built by mistake. The EM reverting them would do under its own authority what the classifier
withheld from the executor (permission laundering). The files stay out of the commit and the run's
trail names them so the PM can clear them.

**Staying awake.** The container is reclaimed on session inactivity and background work does not
count, so a quiet EM kills a fired wave: journals stop mid-run with no halt verdict. A `Monitor`
on a poll interval holds the turn; re-arm it at expiry. File and commit counts stay flat on live
and dead runs alike, so they cannot size it. Repo volumes and settings home survive reclamation, so
an unpushed commit is the only loss: push after every wave. A mid-run `/compact` can take the
Workflow down with no retry and no verdict.

## Tracker sweep procedure

Not engine-computed today (no CLI reads/writes `state/workstreams/`, `tasks/*/todo.md`, or
`ROADMAP.md` for an item's completion state) — grep each item's codename across those three, mark
matches in-progress at dispatch and done/blocked at resolution, fix any gap an executor's own
sweep missed. Runs twice: once per item at wave-dispatch time, once as a final pass at Phase 6
before the tracker-sync commit. **Engine gap:** no producer exists for this read/reconcile/write
loop — reported to the engine side as a batched gap rather than invented as a CLI here.

## Phase 1 — inventory mechanics

**Run-id minting.** Typing `/mise-en-place` fires `mise-autofire.py`, which mints the run id
through the engine (`backlog-grind-assemble mint-run-id mise-en-place`) and hands it back as
`additionalContext` alongside the brief already computed against it — quote that id rather than
inventing one; the hook is advisory and fails silently, so if none shows up, mint it yourself
(`mint-run-id mise-en-place`). There is no environment-variable carrier (an inline `VAR=value`
prefix is unparseable by `cmd.exe`, which is why the environment was declined as the carrier) — the
flag travels on the same call, every time.

**Inventory scout dispatch template:**

> Read every queued item's spec and produce a structured inventory at
> `state/mise-inventory/<run-id>.md`. Open the file with frontmatter carrying `run_id: <run-id>`
> and `start_sha: <the SHA I give you in this brief>` — the Phase 6 review-scale check reads that
> field off this record. For each item, emit one row: identifier | spec path | one-line summary |
> declared file footprint (write targets) | dependencies (item IDs) | verification method |
> complexity (S/M/L) | disposition. Do NOT summarize the specs into the EM's context — write the
> table to disk and reply `DONE: <path>`.

Sources the scout checks, in parallel: `tasks/*/todo.md` (ready/pending plan items); enriched
stubs (chunk dirs status "Enriched"/"Reviewed"); the PM's explicit `$ARGUMENTS` list, if any
(canonical when present); claimed batons from Phase 0a (inventory the work *inside* them — plans,
spines, next-step queues — never re-resolve the artifacts themselves); open `tasks/*/` dirs.

**Authorization basis.** The record must carry, at the top before the chunk table, which plans or
items the PM named at invocation and when — a run's authorization-of-record is the autonomous-run
sentinel's content, but that's a bare mode string with no elaboration; the inventory record is the
durable, human-readable trace corroborating it.

**Small-runs exemption.** 3 or fewer items the EM has already read this session (PM listed them
inline with brief specs) may skip the scout. Default is to dispatch.

## Pre-Dispatch Verification

Per backlog-sourced item (`state/bug-backlog/*.yaml`, `state/debt-backlog/*.yaml`, a plan stub
marked pending): dispatch a Haiku agent to read the cited file:line for whether the pattern still
holds, check recent commit history for a fix, return `still-open`/`already-fixed`. Drop
`already-fixed` items before building the queue.

**Falsifier integrity, same phase.** One `falsifier-integrity-reviewer` dispatch per plan-sourced
item carrying `prime_exit_criterion.falsifier`. The phase marshals every input — `criterion`,
`how`, `baseline_output`, `expected_when_true`, `baseline_ref` verbatim from the plan, plus the
`can_report_red_report` JSON path produced by
`"${COORDINATOR_SETTINGS_HOME:-$HOME/.agent-coordinator-settings}/bin/instrument-can-report-red" --json` (PowerShell: `& "$env:COORDINATOR_SETTINGS_HOME\bin\instrument-can-report-red.exe"`, same arguments) — so the reviewer never opens the
plan. That is the blinding invariant, not a convenience: a review whose findings may be fed back
to an instrument must see no more than that instrument was allowed to see, and the AC table and
spine are outside it. `BROKEN` routes the item out with the tell named; `UNREVIEWABLE` (a
non-Python instrument, or a described manual check) is not a defect and is reported as itself.
Tells, worked examples and what the narrowing gives up: `docs/wiki/reviewer-pipeline/falsifier-integrity.md`.

## Phase 2 — sequencing detail

**File-overlap analysis.** Write targets, not just reads. A consumer-layer item (UI component,
CLI surface, renderer, or any layer consuming data produced elsewhere) can name a well-formed
footprint and still be unbuildable if the data it needs doesn't reach that layer — confirm as a
cheap pre-flight that the data is available, and if it must be plumbed from a producer layer, that
producer is part of the footprint, not a follow-up. Stub-level `touches:` frontmatter supersedes a
cached README/STUB-INDEX dispatch graph, which drifts as stubs rename write targets.

**Multi-plan convergence (2e), when N whole plans converge on shared surfaces:** enumerate a
write-claimant table (every file with >1 writing claimant); assign one owner per contended file
with an explicit ordering rule (shape: a hot-file table — file |
claimants | owner/rule); detect duplicate mechanism (two plans independently designing the same
thing — resolve by adjudication into one canonical spec, never let both build it); shared
citations aren't shared writes, only actual write-targets serialize; partition by surface family
into phases each ending at a gate and commit boundary (the wave, not the phase, is the actual
commit boundary); output a conductor document at `docs/plans/<date>-<slug>.md` (`type: conductor`,
`governs:` list) — a sequencing layer, not another plan; the governed plans stay authoritative.
This step's output feeds Phase 5's cross-plan DAG model (memoized promises, each `await`ing its
own deps then dispatching): one executor per HOT file, split a chunk by file-owner when a
shared-file edit would force a cycle.

## Phase 5 — execution mechanics

**Vehicle default.** ONE background Workflow for the whole run — the cross-plan DAG above carried
across every wave, executors and verifiers alike, never a hand-typed `Agent` sequence and never
one Workflow per wave. Every `agent()` call passes `model: 'sonnet'` explicitly; width is the
spine's DAG, and admission is by measured load
(`coordinator_core/ops/dispatch_emit/admission.py :: await_admission`), not a count; a `/handoff`
may still be elected at a wave boundary (the conductor document's run instructions).

**Why, and why the reason is in the doctrine.** Hand-dispatch spends EM context, the binding
constraint in a mise run by definition — the run exists because the backlog exceeds the window,
and each `Agent` call routes a brief, a completion notice, and the follow-up reasoning through it.
A six-item run hand-dispatched eight times (half of them verifiers) keeps all of its subagent
token spend in-window. **There is no single-wave carve-out**: a one-wave run is where a
Workflow is cheapest to author, and "only one wave" is not a shape a Workflow cannot express
(`workflow-orchestration.md` § What qualifies as a carve-out). The failure guarded against is not
disagreement with the default — it is the default going unread at the moment the EM is loading
plans and sequencing items.

**Verifiers ride inside the Workflow.** `provision-sidecar` resolves `report_type_map` on the
Workflow path (`subagent_sandbox.engine.load_policy`, the second consumer in
`coordinator/subagent-sandbox-policy.yaml`'s header), so a typed sidecar is available where no
`Agent`-tool hook fires. Call `provision-sidecar --agent-type <type>` for any phase whose row is
not `run-report`. Verifying outside the Workflow halves the saving and the mechanism does not
force it.

**Autonomous-run sentinel.** `misc-session-and-guards autonomous-sentinel enable --mode
mise-en-place` before the first dispatch; `disable` at Phase 6. The `--mode` value is load-bearing:
it's what distinguishes a `/mise` sentinel from an `/autonomous` sentinel for any content-inspecting
reader, even though today's readers (`postuse_advisory_dispatch.py`, `nudge_em_code_dispatch.py`,
`nudge-autonomous-askuserquestion.py`) check only presence. `/mise` and `/autonomous` stay
decoupled at the posture layer — `mise-en-place` mode is hand-off-at-pressure (CONTINUANCE
terminal), `autonomous` mode is ride-compaction; composing both needs both commands invoked
explicitly.

**Per-item dispatch.** Mark `in_progress`, sweep the item's codename across
`state/workstreams/`/`tasks/*/todo.md`/roadmap files, mark in-progress. Dispatch a Sonnet
executor, `run_in_background: true`, `mode: "auto"` — prompt carries the full spec (or path), the
Phase 2 footprint, and the assembler's `d-mise-executor-dispatch-prompt-template` fields
(`anti_hallucination_preamble`, `footprint_constraint_template`, `self_verify_constraint`,
`done_summary_constraint_template`), injected verbatim with `[item-id]`/`[list]` filled per item —
never retyped. Items needing accumulated coordinator context (coherence decisions, cross-file
awareness) run sequentially in-coordinator instead — the rare exception.

**Completion handling.** An idle notification without a DONE carries no completion/stall signal.
Check disk first: the DONE-summary path and `git status --porcelain -- <footprint paths>` (not
`git diff --name-only` alone — that's blind to created files). If disk is inconclusive, prefer a
`SendMessage` ping over re-dispatch. Never spawn a second agent onto a live agent's footprint.

**Verifier dispatch.** Pull `d-mise-haiku-verifier-dispatch`'s fields (`evidence_source`,
`enum_set`, `output_path`, `model: haiku`) from the assembler brief and dispatch against them —
the CLI (`dispatch-haiku-verifier`) has no subprocess path to spawn the agent itself, so the EM's
orchestrator issues the dispatch, filling `<item-id>` in the output path per item. Batch all wave
verifiers after all wave executors return; the wave gate moves only when every verdict is `PASS`.
On any non-PASS: re-dispatch with adjusted spec, revert out-of-bounds changes and re-plan
footprint, defer to a later wave, or early-stop, working from the verdict + diff, never the
executor's transcript.

**Wave-gate commit.** `backlog-grind-assemble apply mise-en-place --wave-path <path>... --granularity
per-wave --message "mise: wave N — <items>"` — one `--wave-path` per changed path in the union of
every item's `git status --porcelain -- <footprint paths> | cut -c4-` output (the `cut -c4-` strips
porcelain's two-char status prefix so `git add` can consume a bare path list; feeding raw prefixed
lines fails with "pathspec did not match"). Never `git add -A`, never coordinator-safe-commit
without `--expected-branch`. Post-commit hook pushes automatically — poll `git branch
--show-current` between waves in case a concurrent session flipped it. Recovery commits (crash,
infra blip, partial-failure patch) do NOT advance the chain — re-arm the wave gate explicitly
before the next wave.

**Peer-session commit collision — the discriminant, and why it is not churn.** Concurrent-session
churn is a peer commit that sweeps staged changes or splits attribution on paths this run does not
own; it is the ordinary agree-case and the run continues. A **collision** is a peer commit landing
inside a path this wave declared, between the wave's dispatch and its gate. The check is one spawn
per wave — `git log <wave-dispatch-sha>..HEAD --name-only -- <wave footprint paths>` — and it runs
*before* the commit, because after it the merged state is already in the run's own history and the
verifier cannot tell whose change it is reading.

Why the never-revert leg is a hard block rather than a judgment call: an unattended run
rewriting another session's history is the irreversible-harm class, the one carve-out where
walling the wrong path off beats making the right one cheaper. The rule itself — the check, its
placement before the commit, and the next call on each verdict — is stated once, in
`coordinator/commands/mise-en-place.md` § Wave gate.

**Partial wave landing.** Some items in a wave landed and some did not — a crashed executor
mid-write, a footprint half-written, an item whose verifier never returned. Why the gate commits the PASSed items' footprint
paths only and never the wave's union: committing the union lands half-written work under a
message that names the whole wave, and the next session reads it as delivered. Why a scoped
revert rather than a bare `git checkout`/`git clean`: those reach a peer's uncommitted work on a
shared branch, so the blast radius is another session's, not this run's. The rule — what returns
to `pending`, what the wave may announce, and why unlanded items resolve CONTINUANCE — is stated
once, in `coordinator/commands/mise-en-place.md` § Wave gate.

## Phase 6 — tail mechanics

**Backlog-exhaustion check.** Reads the CLOSED terminal-disposition set off the live per-item
ledger (mechanical, not EM recollection): executed-and-PASSed; routed out at Phase 0 (by
construction absent from Phase-1 inventory — the denominator is "Phase-1 inventory plus Phase-0a
batons put back down"); dropped `already-fixed`; put back down at Phase 0a; routed out mid-run with
a named reason. Anything else is non-terminal. Resolves COMPLETE (all terminal) or CONTINUANCE (any
non-terminal). This SELECTS terminal wording; it never gates whether the tail runs — a run stopping
mid-backlog still needs the full tail (gating would leave an unreviewed diff on the branch).

**CONTINUANCE.** The expected ending for a large run, not a rare elected exit — wording must not
read as apology or error ("stopped short," "incomplete run"), since framing it that way pushes
future EMs back toward misreporting COMPLETE. Requires a `/handoff` naming: the exact resume
invocation; a Phase-0-bypass assertion for the remaining items (already gated — don't re-run it);
the pre-computed wave map for the remaining items (don't re-derive Phases 0-2). Under hibernate
mode, author and commit the handoff BEFORE `shutdown /h` — the successor artifact must not die
with the session.

**Anti-vacuity gate.** `git status --porcelain -- <union of this run's declared footprint paths>`
— scoped, never a bare unscoped check (the shared workstream branch treats sibling dirty files as
normal per `CLAUDE.md § Concurrent-EM Git Operations`; an unscoped check would misfire on another
session's work and wrongly direct a commit of files this run doesn't own). Non-empty means a wave
commit was missed — repair via the wave-commit op before freezing the diff.

**Review routing.** The emitted inventory script runs the review wave over the run diff
(`coordinator/contract/review-roster-fragment.md` § Required on every code-landing emit). The wave's
range must include ancestor commits nobody reviewed: a run-scoped review over a large diff
returned zero findings where the chain-scoped partitioned review over the same work plus its
ancestry returned several (`coordinator/docs/contracts/run-close.md` § review scope). The close does
not yet read the wave's receipt, so the tail owes the routing obligation: freeze the diff
(`freeze-review-diff --range "<start-sha>..HEAD" --slice-id "mise-<run-id>"`) and name, in the tail
summary, either `/workstream-complete` to cap or `/handoff` with review-and-cap as the successor's
remit — "the PM will run it later" is not a discharge. On a branch shared with concurrent sessions,
`freeze-review-diff` refuses to write a trail record covering another session's commits; use
`--paths` scoping to this run's footprint, never narrow the range to shed coverage.

**End-of-run verification pass.** Scan DONE summaries for deferred verification (executors are
footprint-scoped only). Run every test file the cumulative diff touched, once, EM-only, each path
named literally — the suite guard reads paths held in a shell variable as a bare `pytest` and
refuses. This pass earns its place: it is the only one that sees cross-plan defects, where each
plan's own tests are green alone and the combination is not. A deferred fast- or full-suite
command is never run here: the guard refuses it without a PM grant. Name it in the tail summary
with the files you ran instead.

**Baton disposition.** No baton this run claimed stays claimed by an ended session. A baton whose
governing plan is stamped `implemented`, or whose workstream concludes terminally-positive, is
flipped terminal by the engine's terminal-state cascade — there is no manual flip step or verb.
`pickup-assemble apply` reaches only claim-side verbs, so running it on a finished baton re-claims
rather than closes it. A baton still advertising live work after either event is a **defect**:
report it, never hand-correct it. `pickup-assemble drop` anything unstarted;
`/handoff` for anything genuinely mid-stream. Succession is N→1: one successor handoff names every
non-primary baton's residue explicitly (the successor's filename/`deliverable_id` derive from the
primary alone).

**Hibernate tail.** Precondition is all three: this run's own footprint clean, all wave output
committed and pushed, no PM-tradeoff items outstanding in the tail summary — not merely "no
unpushed commits," which a run with nothing committed satisfies vacuously. Scoped
`git status --porcelain -- <footprint paths>` (not bare-unscoped, for the same
shared-branch reason as the anti-vacuity gate) before hibernating. If push fails, do not hibernate.

**Subtractive adjudication — the landing rules, which is where the contract lives.** The agent
file is inert without them; they belong in the phase and the landing, never in the brief.

- **Ledger construction.** Candidates come from review-layer artifacts inside this run's own sha
  range: every finding whose `## Findings Ledger` row status is `applied` or `deferred`, keyed
  `<sidecar-stem>#finding-N`, with its reviewer, severity, reviewer verdict, ledger row status,
  sidecar path and touched files. Each is stamped `costRank` by the size of the
  applied change, so the ranking is the code's. **A ledger built from the run diff or an
  executor report widens the adjudicator's authority silently** — the source is the thing to check
  in review, not the agent's wording.
- **Id join.** Drop any verdict whose `candidateId` is not in the emitted set, recorded as
  `rejected: unknown-candidate` rather than discarded. This is the boundary, and it is total:
  EVERY verdict carries a `candidateId` and no second target field — no path, line, symbol,
  chunk or sha — so executor-built code has no spelling here.
- **Derivation, this phase's job.** The agent names a candidate; the landing resolves what the
  verdict reaches. `spinoff-to-cap`'s spine chunk and `kill-and-revert`'s commit range both come
  from the candidate's ledger-recorded touched files, joined against the run's spine and its
  wave-commit ledger — neither is a field the agent supplies, and neither may be asked of it.
  A candidate's touched files can span more than one chunk, so the chunk resolution is a SET;
  cap across all of them rather than picking one. Reverting stays conditional on the derived
  range lying wholly inside this run's own wave commits.
- **Coverage.** A candidate with no verdict is `unadjudicated`, never accepted. Coverage is
  computed against the ledger, not asked of the agent; any `unadjudicated` makes the phase
  INCOMPLETE and the run's verdict line may not read COMPLETE.
- **Attestation.** Reject an `accept` on a `costRank` 1-3 candidate carrying no `whyKept`, and an
  all-`accept` return carrying no `nullResultAttestation`, so the cheapest return is not also the
  shortest.
- **Blocking-finding remit gate.** Key on the **finding's own** `severity` at `P0`/`P1` — on the
  value, never on presence, since every finding carries one — never on
  the reviewer's verdict over the whole review — a `BLOCKED` return carries nitpicks too, and a
  review-level key gates every one of them. A `revoke` over a blocking candidate applies where its
  `postReviewEvidence` names evidence post-dating the review (the run's own later work, or another
  applied finding that subsumes it); with none, it is refused as `rejected: re-review`, the
  `rejected: unknown-candidate` shape. Reviewers hold a vote, not a veto.
- **`spinoff-to-cap` never chains.** The return has no dispatchable field and the runner must not
  re-queue on it. It writes a proposal and caps the run; the PM mints with `/spinoff <slug>`.
- **`kill-and-revert` fails safe.** Revert only where the range is wholly inside this run's own
  wave-commit ledger and no later commit touches those paths; otherwise halt for a person with the
  range named.

Every candidate lands in `state/mise-inventory/<run-id>-adjudication.md`, keyed by the same
`run_id` as the inventory beside it. A verdict that reached no file did not happen.

**Empty is the ordinary reading, and it is a result.** The run's review wave writes the
review-layer artifacts, so the ledger is empty only when the wave added nothing; the phase then
records `NO-CANDIDATES` without dispatching. It is also non-empty when the run's own inventory
carried review-integration work, or when the run's start-sha precedes a chained blitz's integration
commits. Nothing here runs a review pass.

**Orphan check.** Created paths only — `git diff --name-status "<start-sha>..HEAD"` filtered to
`A`, intersected with the run's declared `writes:` so the candidate list is what the plans said
they would create, not whatever the diff happens to carry. For each, ask whether any other file in
the tree references it; zero referencers is an ORPHAN-CANDIDATE, named with its path in the tail
summary. One diff spawn plus one search per created path — bounded by the count of created paths,
which is why it rides this phase rather than sweeping the tree.

It is **necessary, not sufficient, and never a correctness verdict.** A surface can acquire a
referencer and still be wrong; a reference from a doc that names it is a reference. So a clean
orphan check licenses no claim that the run's work is right, it gates nothing, it routes nothing,
and it never moves the verdict line. Reporting it as correctness is the failure mode.

**Aggregate review discharge — settled, inherits Phase 6.** The routing obligation is keyed on the
run's **diff range**, and every constituent plan of an aggregate baton lands inside that one range,
so an aggregate needs no discharge statement of its own. `/workstream-complete`'s chain diff covers
a different object — a workstream chain, not an N-workstream aggregate — and is untouched by this.
A PARTIAL-FIRE resolves CONTINUANCE, so its routing target is the review-and-cap `/handoff` the
CONTINUANCE bullet already names, not `/workstream-complete`.

## When to stop — worked detail

Do NOT stop for: routine fixable errors (fix and continue); one-judgment-call ambiguity (make the
call, note it); a harder-than-expected single item (push through); wanting to check in (the PM
authorized the full run); agent recovery (rate limits, crashes, auth failures, uncommitted disk
state, missing subsystem registrations — re-dispatch, audit disk, finish, EM-commit as part of the
wave's single commit; never frame recovery as a choice); concurrent-session churn (another
session's commits sweeping staged changes, attribution splits, shared-file merges — the ordinary
agree-case, closed by `ceremony.commit_v2`, see `docs/wiki/concurrent-em-git-operations/scoped-safety-commits.md`);
subsystem registration gaps (handler on disk, not registered in `Subsystem.h`/`.cpp` — routine
finish-the-work).

Failure-framed early stop: commit current work via the wave-commit op scoped to the flight
recorder's working set; update tasks with where/why/what remains; update plan documents; verify
the branch is on remote; hibernate anyway if hibernate mode was invoked (safe — work's on a branch);
otherwise stop and let the PM read the task list and branch state.
