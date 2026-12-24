# Mise-en-Place Backlog Preparation

## The Process

### Phase 0a: Baton Intake — Claim What You Were Handed

Artifact paths on the invocation line are batons, and **handing batons to /mise is a grab, so it claims.** The claim is a mutual-exclusion check: /mise's file-disjoint wave model coordinates executors *within* a run and gives nothing across sessions, so an unclaimed-baton run is unsafe no matter how clean the wave map is.

**The claims already fired** — the `/pickup` auto-fire covers this surface, extracting baton paths from the argument line (flags, item identifiers, and plan paths filtered out; a plan is inventory input, not an artifact with a claim), briefing each, and claiming wherever the coast was clear. No separate claim mechanism exists here, and there is no hand-edit path to the lifecycle frontmatter.

Residual judgment, all of it `/pickup`'s ordinary shape: resolve open judgment points and claim those batons (`pickup-assemble apply <path>`) before Phase 5's no-stopping rule begins; reconcile each pending list against reality; treat contention per baton — N batons is N independent dispositions, and one standing down never blocks a sibling. Convergence into a single wave map is Phase 2e's job, strictly downstream of N separate claims.

**A claimed baton judged un-mise-ready gets put back down, not carried** — `pickup-assemble drop <path>` returns it to open and ready-to-fire, the same inverse `/pickup` uses, and the run proceeds on the remainder. Announce before Phase 0: "Claimed N batons: [paths]. [M put back down: reason.]"

### Phase 0: Readiness Gate

**Bypass condition.** If the session was opened from a handoff (or the PM's invocation explicitly references one) and that handoff asserts **executability** for the queued items — that a Sonnet executor can finish them from the spec — **skip Phase 0 entirely** and proceed to Phase 1. The bypass is valid when the handoff names the items in scope and asserts that in its body. **`pickup_ready` is not mise-ready and never satisfies this**: it means a session can usefully pick the baton up, which stays true of a baton whose gate is shut — picking it up and discovering the shut gate is a legitimate outcome. **`deployment_state: awaiting_gate`, or a stop condition stated anywhere in the body, disqualifies the bypass regardless of what any other field asserts** — a handoff whose frontmatter and body disagree is resolved in favour of the body. Re-running the gate after a verified handoff is wasted context — large backlogs can blow the EM's window on stub reading alone, which is the failure mode this bypass exists to prevent. Announce the bypass: "Phase 0 bypassed — handoff at <path> asserts executability for [items]." If unsure whether the handoff covers all queued items, do NOT bypass.

**Otherwise:** before inventory, before announcement, before any flight-recorder work — apply the readiness criteria above to every candidate item. A failing item routes out of the run (see the command file for the routing-report format) rather than blocking Phase 1 — reserve stopping the whole run for when the routed residue isn't coherent, or when routing itself would need a PM decision.

**Same-run plan edges are wave order.** A `depends_on_plan` edge between two plans of this run's inventory is ordered by the emitter as a wave edge, the dependent in a later wave of the same run; nothing is withheld to a next run. Ordering between two already-certified plans that write the same path is derived mechanically by `plan.overlap_edges` from their declared `writes:`, with no body edit and no stamp touched (`lesson-triage/mise-seam-check.md`). Tripwire: `A-SAME-RUN-PLAN-DEPENDENCY-IS-NOT-SEQUENCED-WITHIN-THE-RUN`.

**Scout-owned Phase 0 (option, runs over 10 plans).** When the run holds more than 10 plans, the EM may delegate the readiness *reading* to a scout (`run_in_background: true`): the scout applies the readiness criteria to every candidate and returns one compact verdict table (identifier | spec path | verdict | failing criterion, if any) instead of the EM reading each stub. The routing decisions stay the EM's: the EM reads the table, decides which items route out and what the run proceeds on, and owns any stop-the-run call. The option is never mandatory, and the bypass condition above is unchanged.

### Phase 1: Inventory — What's on the Board?

**Bandwidth rule:** The EM does NOT read every stub. For runs with >3 items (or PM-flagged "many items"), dispatch a Sonnet inventory scout with `run_in_background: true` to produce a structured table at `state/mise-inventory/<YYYY-MM>/<run-id>.md` (one row per item: identifier | spec path | one-line summary | declared file footprint | dependencies | verification | complexity | disposition).

**The record MUST open with frontmatter carrying `run_id:` and `start_sha:`** — `start_sha` being `git rev-parse HEAD` at the moment Phase 1 opens, captured by the EM and passed into the scout's brief (the scout cannot know the run's own starting point). This is not bookkeeping: § Phase 6's review-scale verdict is computed over `<start_sha>..HEAD` and reads that field off this record. A record without it downgrades Phase 6 from a computed verdict to an unresolved judgment point. The `spec path` column is load-bearing for the same reason — the verdict's `baton_count` is derived by counting distinct top-level artifacts (`docs/plans/*.md`, `state/handoffs/*.md`, `tasks/*/todo.md`) in that column, so a row whose spec path is elided costs the run a baton in its own review sizing. **The `Footprint` column is load-bearing in the same literal way** — Phase 5 mints the dispatch spine from it, reading only backticked repo-relative paths, so a footprint written as prose stops the mint rather than degrading it. Write the paths in backticks; prose may surround them. **Not `tasks/` — this record is a CONTINUANCE input (§ Phase 6), therefore load-bearing substrate, and `tasks/` is swept aggressively** (project `CLAUDE.md`, state-vs-tasks split). It also carries the run's **authorization basis** — which plans or items the PM named at invocation, and when — not just the chunk table; this is the corroborating detail a later auditor reads alongside the sentinel (`docs/wiki/planning/plan-execute-session-split.md` EXCEPTION 3). The scout writes to disk and returns `DONE: <path>`; the EM reads the table from disk and works from it for Phase 2 sequencing. The full spec text stays out of the EM's context until the executors load it. **Scope the scout off the working tree.** It reasons from the named specs, never from "what is uncommitted" — a shared tree routinely carries a hundred-plus dirty paths from live peer sessions, and an unscoped read attributes their work to this run. The same footprint discipline § Phase 6's anti-vacuity gate spells out applies here, one phase earlier, where the misattribution enters the ledger rather than the verdict.

**Disposition column — live, not a snapshot.** The `disposition` column is UPDATED AT EACH WAVE GATE (§ Phase 5, wave-gate commit step) as items resolve, not written once by the scout and left stale. Phase 6's exhaustion check reads this column directly — a mechanical read of the on-disk ledger, never EM recollection. Each row's disposition is one of the CLOSED SET § Phase 6 defines.

Sources the scout (or the EM, for ≤3-item runs) checks:

1. **Plan files:** `tasks/*/todo.md` — items marked ready/pending execution
2. **Enriched stubs:** Any chunk directories with status "Enriched" or "Reviewed"
3. **PM's explicit list:** If the PM named specific items (e.g., "PX4-6B through Cesium-D"), use that as the canonical list
4. **Open tasks:** Any `tasks/*/` directories with incomplete work
5. **Claimed batons:** If Phase 0a ran, its claimed set is canonical and already reconciled — inventory the work *inside* those batons (plans, spines, next-step queues), and do not re-resolve the artifacts themselves

### Phase 2: Sequence and Parallelize — Maximum Velocity

The goal is maximum throughput: run as many items concurrently as possible while guaranteeing no two concurrent executors touch the same files.

**Step 2a — Dependency sort:** Order items by dependency (item B needs item A's output → A before B), then by complexity (smaller first to build momentum, unless dependencies dictate otherwise).

**Step 2b — File-overlap analysis:** For each item, read its spec and identify the **file footprint** — the set of files it will create, modify, or read-then-write. This doesn't need to be exhaustive; focus on write targets. Items whose specs name the same files (or the same directories in a "touch everything in this dir" pattern) have overlapping footprints.

**A well-formed file list can still be unbuildable.** For any consumer-layer item (UI component, CLI surface, renderer, or any layer consuming data produced elsewhere), a cheap pre-flight before dispatch: confirm the data the change needs actually reaches that layer. If it must be plumbed from a producer layer, that producer layer is part of the footprint. Tell: spec describes a display/consume change but names no producer file.

**Step 2c — Build parallel batches:** Group items into execution waves:
- **Wave 1:** All items with no dependencies and no file overlap with each other. These dispatch simultaneously.
- **Wave 2:** Items that depend on Wave 1 completions, or items whose footprints overlap with Wave 1 items. Again, no file overlap *within* the wave.
- Continue until all items are assigned to a wave.

If every item overlaps with every other item (e.g., they all touch the same config file), the result is N waves of 1 — purely sequential. That's fine; the analysis cost is trivial and the answer is honest.

**Step 2d — Identify risks:**
- **Sequential chains** where one item's output feeds the next (forced ordering)
- **Risk items** that might block the run if they fail (sequence these early)
- **Shared-file bottlenecks** — files that force serialization across many items (note these; they're candidates for splitting the item's spec to isolate the shared-file edit)

**Step 2e — Multi-plan convergence (when the input is N plans, not N items).** Steps 2a-2d sequence a flat item list. When the input is N plan-blitz-ready plans/batons converging on shared surfaces, run this branch before dispatch. This step is where cross-plan `writes:` collisions and unpromised exports are checked, since no plan-blitz agent checks them. It is Phase-2 prep work — EM/Opus judgment, including a reviewer dispatch to adjudicate a duplicate mechanism, is in-bounds here; autonomy still begins at Phase 5, not before.

- **Write-claimant table.** Enumerate every file with more than one *writing* claimant across the plans.
- **One owner per contended file**, with an explicit ordering rule wherever two plans must both touch it. Reproduce the shape of the nine-baton conductor's hot-file table — one row per file: file | claimants | owner/rule.
- **Detect duplicate mechanism** — two plans independently designing the same thing. This is the failure that motivates this branch. Resolution is adjudication (a single canonical spec both plans then consume), never letting both build it.
- **Shared citations are not shared writes.** A naive grep over-reports contention; only actual write-targets serialize.
- **Partition by surface family into phases**, each ending at a gate and a commit boundary. A 2e phase is realized as one or more Phase-5 waves; the wave, not the phase, is the actual commit boundary.
- **Output a conductor document** at `docs/plans/<date>-<slug>.md` with `type: conductor` frontmatter and a `governs:` list of the plans/handoffs it sequences. It is a sequencing layer, not another plan — the governed plans remain the authoritative chunk bodies, and a picking-up session reads the conductor instead of all N plans.
- **DAG/hot-file execution mechanics (Phase 5 consumes these inputs):** model the full cross-plan DAG as memoized per-node promises — each node awaits its deps, then dispatches, and every chunk fires the instant its true deps clear rather than serializing behind artificial wave boundaries. Two structural rules keep this collision-free without worktrees: **one executor per HOT file** (a file touched by multiple chunks gets a single executor doing ALL its edits, sequenced after that file's latest dep), and **split a chunk by file-owner** when a shared-file edit would otherwise force a dependency cycle.

**No worktrees. Ever.** Worktree creation, branch management, and merge conflict resolution cost more time than they save at agent execution speed. The file-disjoint constraint is the coordination mechanism — if it's upheld, parallel executors on the same worktree cannot conflict. If an item can't be made file-disjoint, it runs in a later wave.
