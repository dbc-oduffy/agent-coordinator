# Executor Sidecar and Discipline


Reference for the mechanisms that keep executor subagents inside their lane: the run-report sidecar (record-of-work surface), the plan-body/archive immutability hooks, the touched-files/branch-pin scope guards, and the self-commit gate. These are the enforced, structural counterparts to the doctrine prose in `agents/executor.md`.

## Overview

An executor is a scoped subagent: it gets a dispatch brief, a declared file scope, and (usually) a sidecar to record its work. Four independent enforcement families keep it honest:

1. **Sidecar / run-report** — where the executor records what it did, separate from the plan it's executing.
2. **Plan-body immutability** — the executor cannot edit the plan doc it's working from.
3. **Archive-write confinement** — the executor cannot write into `archive/` except one sanctioned fallback path.
4. **Touched-files / branch-pin scope** — commits are checked against declared scope, and self-commit is gated to EM-only by default.

## Key Decisions

### Sidecar mechanism: universal run-report subsumes flight-recorder
<!-- src: plan34-005 plan34-006 plan34-007 plan34-008 plan34-009 plan34-010 plan34-011 plan34-013 -->

The flight-recorder sidecar was **subsumed**, not left to coexist alongside a newer mechanism — PM-ratified over the additive-option alternative (DEC-1). There is now one sidecar mechanism for every scoped subagent, chunk executors included.

- **Injection point**: folds into `enforce-agent-dispatch-mode.py`, one of two `updatedInput` emitters inside the `preuse-agent-dispatch.py` fan-in (the other is `guard-agent-model-pin.py`'s tier-sibling reroute); the fan-in threads them REPLACE in leg order. The emit-gate widens to fire on *either* mode-elevation-needed *or* sidecar-provisioned (DEC-2).
- **Schema**: a superset of flight-recorder fields plus universal fields. `divergence` is object-typed (`{diverged, summary, detail}`), not an array — this keeps it backward-compatible with existing flight-recorder consumers (DEC-3).
- **Injection framing is unconditional, not an offer**: DEC-4 governs whether a sidecar gets provisioned at all — only `report_sidecar`-eligible types get one prescaffolded, so ineligible types aren't over-provisioned with empty docs. It never licensed treating a sidecar that WAS provisioned as optional to fill. The typed-sidecar contract made that explicit: the sidecar is prescaffolded before the agent's first tool call and its required fields (`divergence`, etc.) are a deliverable. The injected notice text reads "fill it in as part of this dispatch... completing it is expected, not optional" rather than "if you need it" — a live dogfood run found an executor read the old offer-shaped wording as license to leave its sidecar at scaffold.
- **Eligibility (`report_sidecar` policy key)**: a distinct write-capable/multi-step allowlist drawn across both confined *and* exempt agent categories — not a subset of confined alone. A miss fails open to ineligible. `coordinator:executor` is included (DEC-5).
- **Deterministic `provision_key` for chunk executors**: pre-flattened as `<plan-slug>.<chunk-id>` — a single dotted segment (e.g. `2026-07-13-subagent-run-report-subsume.C5`). The dot survives sanitization because it's on the character whitelist, which is what prevents a `<plan-slug>/<chunk-id>` nested form from colliding (DEC-6).
- **Migration then retirement**: the flight-recorder producer chain — the engine repo's `coordinator/bin/fan-out-dispatch.py`, `coordinator-doc-new`, `execute-plan`, `workstream-complete`'s `d-fold-execution-observations` directive, `coordinator-fold-execution-record` — migrates onto the run-report shape first; only then does the flight-recorder schema and the `tasks/*/flight/` path get retired (DEC-7).
- **Carve-out enforcement lives in a different hook family than expected**: the `tasks/<slug>/flight/` write carve-out is enforced inside the plan-body-immutability hook chain (`coordinator/hooks/scripts/preuse-write-dispatch.py`, dispatching to the engine repo's `block_subagent_plan_body_write.py` write-guard), not the sandbox/archive-write hook. Don't look for it under the sandbox confinement family.

### Plan-body immutability
<!-- src: plan17-012 -->

Executors do NOT edit the plan markdown body they're executing — no touching `Status:`, chunk sections, the ledger, or acceptance criteria. `coordinator/hooks/scripts/preuse-write-dispatch.py` (PreToolUse hook; dispatches to the engine repo's `block_subagent_plan_body_write.py` write-guard) denies these writes structurally. The dispatch brief must explicitly name the plan doc as out-of-scope, so the executor doesn't burn context attempting (and getting blocked on) a write it was never going to be allowed to make.

### Archive-write confinement, with one sanctioned exception
<!-- src: plan11-039 plan11-040 plan11-041 plan11-042 plan11-043 plan11-044 -->

The engine repo's `coordinator_core/write_guards/block_subagent_archive_write.py` is a PreToolUse deny hook: it emits `hookSpecificOutput.permissionDecision` to stdout and exits 0. This is the **correct** deny protocol — do not use `{"decision":"block"}` to stderr with exit 1, which is a non-blocking failure mode that silently lets the write through.

The hook exempts, by path shape, the executor's one authorized fallback write: a completion-log entry at `archive/completed/YYYY-MM/<entry>.md`, per `executor.md § Archive Fallback`. This is explicitly sanctioned behavior, not a gap — the hook must not block it.

PM resolution on scope: **HYBRID** — keep the archive subagent-block hook *and* baseline rules, applied across all 10 flagged paths (not hook-only, not doctrine-only). Two of the resulting entries deserved standalone treatment: E1 (sidecar immutability landed as a `## Sidecar Immutability` section in the now-retired `review-integrator.md`'s baseline prompt, not just the dispatch brief) and E5 (the archive-write hook itself, above). The remaining entries (E2–E4, E6–E10) are narrower doctrine calibrations — coarse `agent_id` gating, sidecar disposition annotation, dogfood binding — folded into existing surfaces rather than new mechanisms.

### Touched-files scope and branch-pin
<!-- src: plan03-006 plan03-007 plan03-008 -->

Scope tracking uses **`agent_id` linkage**, not `parent_session_id`. Two mechanical writers cooperate: an EM-side `track-dispatched-agents.py` (PostToolUse hook on the `Agent` tool) and a modified `track-touched-files.py` that writes `agent_id` from the subagent side.

`--scope-from` mode deliberately **skips** the agent-id union — the declared scope is treated as exhaustive. Any out-of-scope dirty file fails the commit unless `--allow-out-of-scope-dirty` is passed. This is a stricter, opt-in mode distinct from the default agent-id-union scope check.

(The original plan that proposed this was split after the Staff Engineer review: Issue C moved to a session-misidentification fix, Issue A became the agent-id-linkage plan above, and Issue B carried forward unchanged in the parent plan.)

### Executor self-commit gate (EM-only by default)
<!-- src: plan17-014 plan17-015 plan17-016 plan17-017 -->

Per the PM's commit-model ruling (AC6, the subagent commit model), the executor does not commit
at all — it writes/edits and reports back, the EM commits. The engine's M4 PreToolUse guard
(`coordinator_core/bash_guards/`) denies any `git commit` (plain or via `coordinator-safe-commit`)
that resolves to a Sonnet/Haiku subagent context; there is no authorized executor commit path. See
`scoped-safety-commits.md § 8` and for the parallel gate there.

Executors set no context variable and take no gate-arming first action. Enforcement is
non-cooperative: the PreToolUse chain resolves the caller from harness-supplied identity the agent
cannot unset, and the commit guard denies `git commit`, `coordinator-safe-commit`,
and the invoke CLI on any committing op however the command is spelled.

**That denial is the commit guard, not Bash confinement, and the distinction is load-bearing.**
`coordinator:executor` is NOT in `_CONFINED_FINDINGS_AGENTS` — it runs on the unconfined Bash
ruleset and always should, being an implementation agent
(`[[bash-confinement-two-classes-only]]`). Its build and test invocations are not allowlisted
against; only committing is denied, by a guard that applies whatever the caller's confinement
class. Describing the executor as confined-with-a-commit-relaxation inverts which mechanism is
doing the work, and predicts allowlist denials on a surface that has none. Nothing an executor does or omits arms or disarms this. A signal
the subagent could `unset` (a cooperative, fail-open env-var gate) would not meet this bar, which
is why enforcement is non-cooperative and harness-resolved rather than agent-armed.

## Patterns

### Escalation classes: FIXABLE vs STRUCTURAL vs BLOCKED
<!-- src: plan01-003 -->

Executor failures split into two classes with different handling:

- **FIXABLE** — type errors, import issues, minor logic bugs. Fix-forward, capped at 2 attempts.
- **STRUCTURAL** — the approach is wrong, the spec contradicts itself, a dependency is missing, or the change would break an unexpected surface. Escalate *immediately* with a structured BLOCKED report: name the specific issue, what was tried, and a suggested resolution. This lets the coordinator update the spec and re-dispatch rather than burning attempts on a doomed approach.

The discriminator is the same correctness-vs-direction split used elsewhere in doctrine: a FIXABLE problem is local and mechanical; a STRUCTURAL one means the spec or plan itself needs to change before more attempts are useful.

### Recovering partial executor output after a crash
<!-- src: hand01-025; also c7-014 (distill run 2026-08-06-14h38) -->

When an executor's output survives a crash mid-chunk, the recovery path is **recover, not re-run**: verify the partial output against the plan's acceptance criteria, then commit the verified union. A live example (C9) recovered this way rather than being re-dispatched from scratch — re-running throws away correct partial work that a verification pass could have salvaged.

The same recover-not-rerun precedent holds at wave scale, not just per-chunk: in a five-way parallel executor wave, two of the five crashed mid-response. Their partial work had already persisted to disk, so the remainder executors picked it up and finished it rather than the crashed chunks being re-run from scratch. This is the multi-agent-wave analogue of the single-executor recovery pattern above — persisted partial work survives a crash and is a completion input for whichever executor picks it up next, not a discard-and-restart signal.

### Freeze a review slice per-commit, not as a range, on a shared branch

A partitioned `/workstream-complete` review that freezes its slices with a contiguous range —
`git diff <first>^..<last>` across this session's own commits, or the `range=` the brightline
gate prints — hands the reviewer someone else's work. On a concurrent shared branch that range
also spans interleaved peer commits, and if the range base predates a file's creation the
reviewer sees untouched files as brand-new additions.

The skill already states that a review-trail `sha_range` must contain only this session's own
commits, and that a contiguous range spanning them is usually impossible on a concurrent branch.
**The identical constraint applies to freezing the review DIFF itself** — that is the part
nothing said, and the part that keeps getting re-learned.

Freeze per-commit (`<sha>~1..<sha>` — `~1`, never `^`: cmd.exe eats a literal `^` in argv on Windows) and concatenate, or filter the range by an explicit pathspec
of the session's own touched files.

Two symptoms to recognise, both of which cost a reviewer a diversion before they reach you:
a reviewer reporting a finding about a file you do not recognise touching, and a reviewer
reporting a one-line edit as a several-hundred-line "new file".

### Residual routing: mid-execution discoveries go to ceremony, not plan prose

A residual discovered mid-execution — a defect, gap, or follow-up noticed while working a chunk but out of scope for it — is **routed, never written into the plan body as prose**. Dumping it inline (an ad-hoc paragraph under the chunk, a footnote in the ledger) is itself the violation this rule targets; it also collides with plan-body immutability (§ above) since the executor cannot edit that surface anyway.

`execute-plan § 3d` names the **closed exit set** for a residual — exactly one of:

- dispatch a follow-up agent,
- add a spine row,
- `coordinator-queue-append` (structured bug/debt/improvement queue entry),
- raise a PM scope question.

**Rejected: an inline-rationale license.** A residual has no row, no id, no grouping — there is nothing for a future reader to file it under, so "just leave a note explaining why" is not an accepted sixth option. If none of the four exits fit, that itself is a signal the residual needs PM scoping, not prose.

**Safety net**, in case a residual slips past the point of discovery: `/quick-wrap` step 2 and `/workstream-complete`'s Execution-Residual Sweep both re-check for undisposed residuals before close.

**Tripwire**: `RESIDUAL-ROUTING-NOT-PROSE` — grep for this identifier before authoring any doctrine or dispatch text that might re-introduce an inline-rationale escape hatch.

## Reference

| Mechanism | Enforcement | Bypass surface |
|---|---|---|
| Sidecar / run-report | `enforce-agent-dispatch-mode.py` injection + `report_sidecar` policy key | N/A — provisioned unconditionally for eligible types; filling it is a deliverable, not optional |
| Plan-body immutability | `preuse-write-dispatch.py` (PreToolUse deny; dispatches to the engine repo's `block_subagent_plan_body_write.py`) | none (hard block) |
| Archive-write confinement | the engine repo's `block_subagent_archive_write.py` (PreToolUse deny, path-shape exempt) | sanctioned `archive/completed/YYYY-MM/<entry>.md` path only |
| Touched-files scope | `track-dispatched-agents.py` + `track-touched-files.py` (agent_id linkage) | `--scope-from` + `--allow-out-of-scope-dirty` |
| Self-commit gate | The engine's `coordinator_core/bash_guards/` PreToolUse guard denies every subagent-context `git commit` (plain or via `coordinator-safe-commit`), non-cooperatively | none — see PM's commit-model ruling |

## Executors do not commit — the retired `expected_branch` convention

Executors never commit — the contract is brief → executor edits → EM-serial commit
(global `CLAUDE.md` § Concurrent-EM Git Operations; `agents/executor.md` Operating
Protocols). A prior dispatch-prompt convention had the EM inject `expected_branch:` into
executor briefs so the executor itself could pass `--expected-branch <name>` to
`coordinator-safe-commit` as a deterministic wrong-branch gate. That convention is
superseded — `coordinator-safe-commit
--expected-owner em-only` fails closed on any subagent-context invocation, so there is no
authorized executor self-commit path left for a branch-pin flag to attach to
(`docs/wiki/concurrent-em-git-operations/scoped-safety-commits.md § 8`).
Branch-pin verification is now the EM's own concern, exercised at EM-commit time against
the EM's own working tree, not something a dispatch brief can delegate down.

*(Former dispatch-prompt convention, since superseded.)*

## Wall-Time Cap and Chunking Threshold for Bulk-Mechanical Dispatches

A single executor handed >5 files of mechanical edits accumulates wall-clock latency and context risk linearly. At >10 files, a single mid-run failure costs the entire batch.

**Default policy for bulk-mechanical dispatches** (rename, refactor pattern, doctrine sweep, format conversion):

- **Chunk at ≤5 files per executor.** Any batch whose unit-of-work is file-bounded and exceeds 5 units gets split before dispatch.
- **Dispatch in parallel waves of 5–10 executors.** Executors cannot observe their own wall-clock latency from inside the dispatch — wall-time caps written into briefs are unenforceable. The real leverage is file-count chunking (≤5 files per executor) plus an EM-side wave-level timeout: the EM sees elapsed wall-clock at dispatch time and re-dispatches survivors with a smaller chunk on slow waves. A CHECKPOINT-file recovery protocol is a future direction, not a current primitive.
- **EM serializes only the commit step.** Parallel executors write their files; the EM performs one scoped commit per wave after all executors in the wave return. Never let parallel executors each invoke a commit helper (→ § Concurrent-EM Git Operations rule: "Parallel executors must NOT each call a touched-files-aware commit helper").

**Generalizes to:** any task whose unit-of-work is a file (or file-bounded chunk) and whose total exceeds 5 units. Prefer fan-out + EM-serial-commit over single-executor sequential.

**Source:** observed empirically.

**One executor = one coherent task; split by *kind of work*, not just file count.** A chunk that fuses judgment/design + wide mechanical sweep + docs into one dispatch is under-decomposed even if file count is below 5. The tell: a long, hard-to-spot-check tail AND a completion criterion that requires three different verification methods (probe test + sync-inventory test + doc grep). That is three chunks, not one. Split at dispatch time — judgment as its own chunk, wide N-surface mechanical sync as its own, docs as its own — each sized to ~5-10 min (15 min hard ceiling) and independently verifiable by a single method. (unified-unreal-path-seeding Chunk 5: 32-min bundled dispatch vs 10-15 min peers.)

## Parallel Wiki-Append Fan-Out

*self.* Parallel executor waves for wiki-append work scale cleanly when each executor edits exactly one wiki and does no queue touches and no commits. The EM holds the queue-delete + commit step serially after each wave. Wiki-append briefs are short (1-3 lines of doctrine appended to a named section), making per-executor work small but parallelism gains substantial when ~30+ named-destination entries need landing.

**Rule:** for `learn-lessons` central-clear runs with ≥10 wiki-append entries across ≥5 distinct destination wikis, prefer fan-out over EM-direct serial editing. Each executor's brief:

- Names the exact wiki path and section anchor.
- Carries the substance to append verbatim.
- Explicitly forbids queue edits and commits.
- Returns `DONE: <wiki-path>` after `ls -la` verification.

The EM-side post-wave step deletes the corresponding queue entries and commits once. This is the wiki-append generalization of the bulk-mechanical dispatch pattern in § Wall-Time Cap and Chunking Threshold.

## Review the Convention-Locking Template BEFORE Fanning Out the Copies — Blast-Radius N Sets the Review Tier

**Review the convention-locking artifact BEFORE fanning out the copies — the propagation factor outweighs normal review-budget discipline.** When N future units will copy a just-built artifact by template, the review tier is set by N (the blast radius), not by the artifact's own size — a one-subsystem diff that 10 siblings inherit earns Opus depth even though budget discipline would normally say one reviewer. Sequence: review + harden the template, THEN fan out.

The handoff listed widget-extract as step 1, but the foundation (H-2 classifier + bt-extract) was the template the other 10 extractors would copy by convention. The predecessor warned "4 reviewer greens each hid a real defect." Running the waived foundation review first — before any fan-out — the Game Dev Reviewer (Opus) returned REQUIRES_CHANGES with 3 P1 + 4 minor, including two masked-skip tests (vacuous green) and a doc gap where `Classify(->GetClass())` (class-provenance) vs `Classify(asset)` (asset-provenance) emit structurally different payloads from "the same locked convention." A single uncaught convention defect would have been miscopied 10×.

Also: de-escalate cross-repo wire-contract findings by reading the consumer's actual parse path — if the consumer keyed off field-presence rather than schema_version, a version-field divergence is a doc-only fix, not a wire break.

## Pre-Derive and Commit the Load-Bearing Design Before Fan-Out — Park with Links on Supersession, Never Orphan

**Pre-derive the load-bearing design before fan-out so a mid-flight supersession leaves reference, not waste — then park-with-links, never orphan or delete.** Commit the Opus-tier design artifact (frontmatter-graph, interface stubs, budget model) before dispatching cheap Sonnet executor bodies; when supersession strikes, it costs only the executor bodies, not the architecture. On stand-down, relocate uncommitted artifacts OUT of `state/handoffs/` into the roadmap/plan dir, add a README with provenance and supersession note, and bidirectionally link from the canonical surviving spec.

A roadmap Phase-2 session committed the per-stub frontmatter-graph template BEFORE dispatching stub-body executors. When a concurrent EM absorbed the workstream and the PM pivoted to build-now, the design survived as durable reference; the half-written stubs were relocated into the roadmap dir and cross-linked from surviving canonical surfaces. Relocating-and-linking (vs deleting or leaving in-queue) preserved a head-start without polluting the concurrent session's `/workday-start` triage with contradictory live items.

## Load-Bearing Scalar Shared Across Parallel Chunks Must Be Pinned in the Serial Keystone

**A load-bearing scalar shared across parallel fan-out chunks must be PINNED as a named constant in the serial keystone before the wave dispatches — never left to per-executor derivation.**

The aggregate-commit invariant's `fraction` was used in 5 chunks but undefined; the Staff Engineer caught that two parallel executors would each pick a different fraction for the same commit pool. Worse, the review-integrator, asked to "pin it," invented contradictory numbers (`LIBCLANG_FLEET_FRACTION=0.50` / `CLANG_BATCH_FRACTION=0.20`) because it modeled two nested budgets as two independent fractions of one pool.

Three corollaries:

- **(a)** Any quantity referenced by ≥2 parallel chunks gets a single named-constant authority module (e.g., `lib/capacity_budget.py`) pinned in the keystone predecessor.
- **(b)** When a nested resource relationship exists, size the inner budget FROM the outer (containment by construction) — don't reconcile two independent fractions post-hoc.
- **(c)** When an integrator pins numbers, the EM verifies the model against the real spawn topology — integrators fill cells, they don't design budget models.

**Nested-resource containment.** When two budgets have a containment relationship (the inner fleet lives *inside* the outer resource ceiling), sizing them as independent fractions of a shared pool produces guaranteed over-commitment. Containment by construction — inner derived from outer — is the only shape that can't produce a contradiction, no matter how the integrator fills the cells. If a review integrator is asked to "pin the numbers" and returns two fractions without checking containment, the EM must verify the model against the real spawn topology before landing the value.

## Sizing pass before deep research saves multiple Pipeline B runs

**Dispatch parallel sizing scouts before committing to full deep-research pipelines — converts "unknown depth per candidate" into "decided depth per candidate" cheaply.**
**Why:** Three parallel sizing sweeps in one session matched each candidate repo to its right intervention shape (catalog→prototype, system→port, off-domain→skip). Pipeline B is heavyweight; running it on all candidates before sizing wastes 2-3× the token budget.
**How to apply:** before `/deep-research --pipeline=repo`, dispatch a sizing scout (`general-purpose` Sonnet, ~30 min, structured brief) per candidate. Fire full deep research only where sizing recommends. Scout briefs should produce a structured verdict (RECOMMEND_PIPELINE_B / PROTOTYPE_ONLY / SKIP) with one-paragraph rationale.

## Load-Bearing Prose Doctrine Gets Read-and-Skipped — Convert to a Disk-Artifact Forcing Function

**A load-bearing dispatch rule expressed only as prose gets read-and-skipped under flow; the durable fix is a disk-artifact forcing function, not louder wording.** The "can't parallelize ≠ one dispatch" rule was present in doctrine and still produced a 23-minute bundled single-executor run because prose, however emphatic, competes with everything else in the EM's context and loses. Restating it louder or in more places does not change the read-and-skip dynamic. What changes behaviour is a **mechanical artifact the EM must produce and a checker can verify** — e.g. a mandatory dispatch ledger written into the plan file whose invariant (`#dispatches == #chunks`) is machine-checkable, so a bundled-everything run is structurally impossible to file as "done."

**Rule:** when a load-bearing dispatch/parallelization rule keeps getting violated despite being documented, stop re-wording and convert it to a forcing function: a required on-disk artifact (wave-map, per-chunk dispatch record) plus a checker that fails when the artifact contradicts the rule. Audit the other load-bearing prose rules in this wiki for the same conversion. This is the dispatch-discipline instance of the general "doctrine alone is not enough — guard at the tool boundary" principle (`tool-output-flakiness-protocol.md` § the enforcement floor, claude-central).

## Parallel Fan-Out Into One New Package Dir Bleeds Scope — Reconcile EM-Side or Predecessor-Skeleton First

**A parallel wave that fans out into a single *new* package directory bleeds scope even with disjoint write-targets and explicit out-of-scope blocks — the first-started executor scaffolds the whole tree (package `__init__`, shared config, dir skeleton) and collides with its peers.** The standard file-overlap pass clears this wave (each executor's *named* write-target is disjoint), but a brand-new package has implicit shared substrate no executor owns: the directory itself, the package marker, the shared `conftest`/`index`/`mod.rs`. Whichever executor starts first creates them; the rest either duplicate or clobber. Disjoint *declared* targets + a nonexistent shared parent = hidden write-overlap on the scaffolding.

**Rule:** for a fan-out whose targets all live in a not-yet-existing package/module dir, pick one:

1. **Predecessor-skeleton-then-fan-out** (preferred) — a tiny predecessor wave lands the package skeleton (dir, `__init__`/marker, shared config) and is verified, *then* the consumer executors fan out into the now-existing tree with no scaffolding ambiguity. This is the § Shared-API Gap pattern applied to *directory* substrate rather than a symbol.
2. **EM-side reconcile** — let the wave run, then the EM resolves the duplicated/clobbered scaffolding files at merge via `git` (dedup the `__init__`, pick one shared config) before the wave commit.

The tell at plan time: every chunk's write path shares a parent directory that does not yet exist on disk. (claude-central.)

## Cross-Plan Coordination — Sibling EMs Fold Each Other's Plan Work Off Disk

**Before dispatching executors against a file a sibling plan also names, grep for the sibling's plan-slug in commit messages and code comments — if your work is already there, mark the chunk DONE-by-sibling in your ledger; do not re-author.** When you are the second-to-execute on a shared surface, write the sibling's spec backlink into your code comment so audit trails resolve both directions.

Concurrent EMs on a shared branch can fold each other's plan work simply by reading plan bodies off disk. One cluster's hard-fail chunk was already on disk before its executor dispatched, landed in a sibling queue-primitive plan's commit with an explicit spec backlink to the originating plan's AC; the dispatched executor found the work already done and reported DONE without re-editing. Cross-plan coordination via on-disk plan bodies + commit-message spec backlinks preserves review provenance and prevents duplicate work — provided each EM grep-checks before dispatching on a shared surface.

## TEXT-ONLY Hallucination Rate Spikes at Fan-Out > 5

The doctrine floor in `coordinator/snippets/disk-first-done-preamble.md` names ~10% Sonnet under load hallucinating TEXT ONLY. **At parallel write-capable fan-out > 5, that rate spikes hard — to 50–60% on small-many-subdir sweeps under concurrent load.** A 9-parallel-Sonnet wave with disjoint scope and identical brief shape produced one executor that wrote ZERO marks despite a `DONE: 39 marks across 8 files` report, plus two more whose reports overstated landed-file counts by 3–4×. Pattern correlates with chunk size (small + many subdirs → high hallucination rate) and parallel-load.

**Measurement provenance:** this 50–60% figure is from a single incident — one 9-parallel wave — measured at or before 2026-07-04, against the harness and Sonnet build current at that time. One incident is enough to justify the cap, not enough to call the rate precise; treat 50–60% as an order-of-magnitude finding, not a calibrated constant.

**How to apply, at any width:** (1) On any fan-out, EM verifies actual on-disk state via `grep -lr <expected-token> <scope>/ | wc -l` and compares to reported counts — disk is the only signal that counts; reports merge what was *attempted* with what *landed*. Delivery verification of every row (code-reviewer brief-conformance rows) is the structural form of this leg. (2) For homogeneous-shape mechanical sweeps, prefer a single deterministic script over N agent dispatches — agents are appropriate for judgment, not bulk mechanical marking.

The static five-executor barrier cap named in an earlier version of this section is retired
(`docs/wiki/em-operating-model/workflow-orchestration.md`); disk verification, not a count, is the
mitigation at any width. **Re-measurement:** the disk-verification leg above IS the re-test
instrument for this incident's hallucination-rate finding — it does not need a dedicated exercise.
The next genuinely-wide mechanical sweep that runs it is the re-measurement.

## Diagnose-Then-Fix — Split the Brief; Frame the Cause as Hypothesis

**A Sonnet executor asked to BOTH diagnose a non-trivial bug AND apply the fix will burn most of its context on investigation and compaction-hit at the moment it needs to write the fix.** Split: read-only scout returns a structured root-cause + locus brief to disk; focused executor takes the brief + named fix + tests + commit. Scout ~5–10 min, executor ~5–10 min; total ≈ one-shot wall-clock without the compaction risk. Diagnosis is a scout-altitude task (read-only, wrong fix impossible); executors are write-capable (wrong fix lands a doctrine violation). A "diagnose-and-fix" brief is a smell of the same shape as a 30-min open-ended executor — the remit is genuinely two remits; size them as two. Killed-executor output is salvageable diagnosis substrate — the last printed text often contains the root cause (the killed agent dumps its working theory before exit); read it and use it to write the focused-fix brief rather than re-dispatching the same open-ended remit. (observed empirically: a killed diagnose-and-fix executor plus a focused refire beat a single open-ended remit that never reached the fix phase.)

**Framing the split-brief is also load-bearing — name hypothesis as hypothesis when killer evidence isn't yet on disk.** When the focused-fix brief is built on a partial diagnosis (killed executor's last output, scout's likely-cause finding), frame the cause as `"evidence suggests X is the cause; verify by Y, then fix Z"` — not `"the root cause is X, here's the fix."` Otherwise the executor applies the fix without realizing a second bug is masking verification, the re-measurement appears to fail, and you are back to diagnosis. Specify the verification shape (instrumentation, trace, ground-truth log) explicitly, with the fix conditioned on verification passing; brief multiple completion signals together (e.g. `result_count > 0 AND grep schema_mismatch shows zero matches on live-query lines`) so a second bug masking the first surfaces immediately. The diagnosis scout and the fix executor each need their own verification step — scouts verify the hypothesis is correct; executors verify the fix lands. (observed empirically: a focused-fix brief named a cosine `configuration_json` fallback as the root cause; the fix WAS correct but a boot-guard mock masked the verification path, producing apparent fix-failure and a wasted re-measurement cycle.)

## Trust-but-Verify on the BRIEF — Calibrated Executor Deviation Is Load-Bearing Signal

**A competent executor's "I deviated from the brief because <reason>" report is signal, not polish to patch over. Welcome the deviation and surface it in the EM commit message so future archaeology sees it.** The standard trust-but-verify discipline targets executor *output*; this is its inverse — trust-but-verify on the *brief itself*. The EM's broader-context read of the dispatch plus the executor's narrow-context read of one file together catch what either alone misses; an executor with one file's full context routinely notices a wrong API name, an ESM-vs-CJS mismatch, or a parity-anchor naming the dispatch brief got wrong. (observed empirically: four executor-side dispatch-brief corrections in one session, including `mockImplementationOnce` for test-bleed avoidance, ESM dynamic `import()` where the brief specified `require()` on a `"type": "module"` package, and a `_BASELINE_MANIFEST_PROBE_COUNT` parity-anchor naming caught via the bump-detection mechanism.)

**Registry-bump parity-gate corollary — adding a row to a versioned registry forces same-commit-window bumps in N other files.** When an executor brief touches a registry, enumerate ALL parity gates BEFORE dispatch — either name them all in scope, OR plan a corollary-fixes chunk in the wave-map from the start. Failing manifest-parity tests outside the executor's declared write scope are the structural tell that a corollary chunk was missing. (observed empirically: adding a field to a versioned registry required six same-commit-window bumps; the corollary chunk landed retroactively, the wave-map should have carried it from the start.)

## Executors Silently Edit "Their" Chunk-Section of the Plan Doc — Plan-Doc Negative-Spec Is Required

**Every executor brief dispatched under `coordinator:execute-plan` MUST carry an explicit "Do NOT touch the plan document — plan-status hygiene is owned by the EM via the wave-map" negative-spec.** The `Write ONLY to <path>` form is necessary but insufficient — agents read the plan as "ours" and silently flip their chunk-section's `**Status:** Execution in progress / complete` metadata, despite the hard-constraint naming a different write target. They mis-interpret the EM's write-ahead pattern (Phase 3a) as their own. Identical confabulation across multiple briefs in one session = pattern, not coincidence; cleanup at end-of-wave (`git checkout HEAD -- <plan>`) is a band-aid, the brief is the fix. (observed empirically: three of four Wave 1 executors independently added a status line to their own chunk section despite explicit `Write ONLY to <path>` constraints.)


