# Mise-en-Place Closeout

### Phase 6: Tail — Close Out the Run

**Backlog-exhaustion check (run FIRST, before anything else in this phase).** Running this tail is CLOSURE, not COMPLETION — nothing above proves the Phase-1 backlog is exhausted. The check reads the C1a disposition ledger in the Phase-1 inventory record (`state/mise-inventory/<YYYY-MM>/<run-id>.md`, § Phase 1 above) — a mechanical read, never EM recollection — and resolves to exactly one of two named terminals:

- **`COMPLETE`** — every item in the ledger carries a CLOSED disposition: executed-and-PASSed, explicitly routed out at Phase 0, dropped as `already-fixed` at Pre-Dispatch Verification, put back down at Phase 0a, or routed out mid-run with a named reason. (Items routed out at Phase 0 run *before* Phase 1 inventory, so they're absent from the Phase-1 table by construction — the denominator is "Phase-1 inventory plus Phase-0a batons put back down", not the Phase-1 inventory alone.)
- **`CONTINUANCE`** — any item's disposition is non-terminal (still `pending`/`in_progress` in the ledger). Non-failure, and for a large run the EXPECTED ending — not an apology, not an error.

**The check SELECTS a terminal; it does not GATE the tail.** Both terminals run the identical tail below (sentinel cleanup, anti-vacuity gate, diff freeze, verification pass, tracker sweep, baton disposition, routing to the capping ceremony) — a run that stops mid-backlog still needs the full tail, or its diff is left on the branch with nothing routing it to review. The difference is terminal wording plus, for `CONTINUANCE`, one extra artifact (below).

**Complete-word guard — canonical sentence:** "The run-level verdict line MUST read exactly COMPLETE or CONTINUANCE; the word 'complete' may not appear as the run's disposition unless the exhaustion check passed. Item-level, wave-level and task-level uses of 'completed' (TaskUpdate, tracker sweep, baton disposition) are unaffected." Mark all item tasks `completed` via TaskUpdate as usual — that per-item use of the word is untouched by this guard; only the run-level verdict line is constrained.

**`CONTINUANCE` requires a handoff** naming three things, because re-derivation cost is what a mid-backlog stop otherwise burns: (1) the exact invocation to resume with; (2) a Phase-0-bypass assertion for the remaining items (they already passed the readiness gate — the successor must not re-run it); (3) the pre-computed wave map for the remaining items, so the successor doesn't re-derive Phases 0-2. Author it via `/handoff` at the terminal — this is the EM electing a PM-gated continuity artifact at a sanctioned decision point, not a plan-authored one. **In hibernate mode, author and commit the handoff BEFORE `shutdown /h`** — otherwise the successor artifact dies with the session. Hibernate-on-early-stop (§ Safety Boundaries below) governs WHETHER the machine hibernates; the exhaustion check governs WHAT TERMINAL WORDING the tail summary uses before it does — an early stop under hibernate mode still runs the exhaustion check, still elects `CONTINUANCE` if the backlog isn't exhausted, authors+commits the handoff, THEN hibernates.

**Inventory-record archival — the run that wrote the record closes it.** Nothing else prunes `state/mise-inventory/`, so absent this step it accumulates one record per run forever, and every downstream reader that has to answer "which record is the current run's" is left guessing among N. On a `COMPLETE` terminal, close this run's record the way every structured queue in this repo closes — `git mv state/mise-inventory/<YYYY-MM>/<run-id>.md archive/mise-inventory/<YYYY-MM>/`, staged into the tail commit, never a delete and never an inline status edit. **The minted spine and its emitted script archive with it** — `<run-id>.spine.md` and the `.workflow.mjs`/receipt beside it are this run's derived artifacts and have no reader once it closes. **A `CONTINUANCE` record stays in place**: it is exactly what the successor handoff above points at, and the successor archives it when its own terminal resolves `COMPLETE`.

That leaves one residue this step cannot reach — a run that died before its tail, whose record no session will ever close. **Phase 1 sweeps those**: before writing this run's record, archive by the same `git mv` every record in `state/mise-inventory/` that is neither this run's nor named by an open handoff. A record whose only claimant is an ended session is history, not state.

After the exhaustion check resolves, mark all item tasks as `completed` via TaskUpdate, clean up the autonomous-run sentinel via:
```bash
"${COORDINATOR_SETTINGS_HOME:-$HOME/.agent-coordinator-settings}/bin/misc-session-and-guards" autonomous-sentinel disable
```
then freeze the run's diff and route review to the capping ceremony (see below), then execute the tail action based on mode, closing with the resolved `COMPLETE` or `CONTINUANCE` verdict line.

**The emitted inventory script reviews the run diff in its review wave.**

The review wave's range must include ancestor commits nobody reviewed, not only this run's own commits: a run-scoped review over a 5,027-LOC diff returned zero findings, while a review over the same work plus its unreviewed ancestry returned eight, across three of four slices. The scope rule is `coordinator/docs/contracts/run-close.md` § review scope. Until the run close lands, the tail freezes the diff and names the close that reads the receipt; "the PM will run it later" is not a discharge.

Per-item Haiku verifiers cover footprint + AC compliance only; the review wave owns review.

Freeze the run's diff before routing, so the capping ceremony inherits a materialized artifact instead of re-deriving a range across a shared branch: `<agent-klabauter-bin>/freeze-review-diff.py --range "<start_sha>..HEAD" --slice-id "mise-<run-id>"` (resolve `<agent-klabauter-bin>` via the `resolve-agent-klabauter-bin` snippet). Take `<start_sha>` from the inventory record's frontmatter (§ Phase 1). It writes TWO files per
slice into `state/review-trail/diffs/` — `<slice-id>.diff` and `<slice-id>.head.sha` — and that
tree is gitignored by design, so absence from the commit is expected and is not a missing freeze.
Say so in the run record rather than leaving it inferred. Tripwire:
`A-GITIGNORED-DELIVERABLE-IS-INVISIBLE-TO-EVERY-COMMIT-BASED-READER`.

**A guard refusal is never answered by narrowing.** On a shared `work/*` branch the foreign-session guard will refuse a trail record spanning peer commits. Slice instead — `--paths` scoped to the run's own footprint, plus per-slice records over the run's own commits (`<sha>~1..<sha>` — `~1`, never `^`: cmd.exe eats a literal `^` in argv on Windows) — never shrink the range to whatever the guard accepts. Where a slice legitimately excludes ceremony bookkeeping (review-trail JSON, subagent sidecars, memo/handoff frontmatter), state the exclusion and its LOC in the tail summary: a silent narrowing reads as coverage.


**Baton disposition (whenever Phase 0a ran):** batons advance automatically. A baton whose governing plan is stamped `implemented`, or whose workstream concludes terminally-positive, is flipped terminal by the engine — there is no manual flip step, and no verb to run. A baton still advertising live work after either event is a **defect**: report it rather than hand-correcting it. Anything unstarted → `pickup-assemble drop <path>`. Anything genuinely mid-stream → a successor via `/handoff`. Archiving is the boot sweep's job. State each disposition in the tail summary.

**A third disposition covers the overlap between per-baton claiming and per-item routing: carried with routed residue.** A baton whose remaining items after Phase 0 routing are still a coherent run keeps its claim — it is neither dropped (whole baton, claim released) nor terminal-flipped (whole baton, work done); the routed items are that baton's unfinished business. Two obligations follow: the routed items appear in the § Phase 1 disposition ledger as `routed out mid-run` with a named reason (the same entry the exhaustion check reads), and they are named per baton in the run's single successor handoff — the tail summary's prose does not survive the session.

**Succession is N→1, and this is the only place it is written down.** However many mid-stream batons the run holds, `/handoff` authors **one** successor — the same single handoff § Phase 6's `CONTINUANCE` terminal calls for, not one per baton. Do not read the per-baton framing of the dispositions above as licensing a successor apiece: Phase 0a's "N batons is N independent dispositions" governs *claiming*, and convergence into one wave map at Phase 2e is what a single successor then resumes.

This is a ratified engine property, not a recipe convenience — `resolve_lineage` returns a single `output_path`, so N→1 fan-in is the only cardinality it can express, and fan-out was considered and **retired** by engine ruling (the engine repo, `state/roadmap/sedge-2026-08-06/COORDINATOR-RESOLUTIONS.md` § Resolution 1). The reasoning binds the sentence: the baton is the unit of **work-continuity**, one per session, and deliverable close-out lives in an off-artifact ledger rather than on the succession edge. Deliverable survival is therefore guaranteed by that ledger, never by successor multiplicity — which is why one successor is correct rather than merely tolerable.

> **What batons 2..N get.** The engine narrates the drop rather than hiding it: on a fan-in,
> `brief()` raises the `j-fan-in-cardinality` judgment point naming every predecessor and which
> one's `deliverable_id` survives, and the successor carries the fan-in set as a
> `additional_predecessors:` down-edge (written unconditionally, matching the `continued_into`
> up-edges stamped on each predecessor), so every dropped leg stays reachable from both ends.
> What the successor does NOT carry is the non-primary `deliverable_id`s — those survive in the
> off-artifact deliverable ledger, never on the succession edge. **The tail summary must still
> name the non-primary batons explicitly**, because the successor's filename and `deliverable_id`
> derive from the primary alone and the summary is where an operator reads the run's own account
> of them.


**Standard (default):**
1. Report the run-level verdict resolved by the backlog-exhaustion check above — COMPLETE or CONTINUANCE, per the canonical sentence — never a bare "done" standing in for it. Per-wave commits already pushed. The PM runs `/update-docs` (and later `/workday-complete` or `/merge-to-main`) separately when ready to integrate. Rationale: `/update-docs` now absorbs the tracker-maintenance, handoff-archival, and atlas-integrity-check subroutines inline, making it a heavier operation than it was when /mise tailed it automatically. PM-gated invocation is the right shape.

**Hibernate:**
1. Verify push — resolve the current branch via the settings-home `coordinator-current-branch` forwarder (never a hand-rolled engine-root resolution ladder), then check the branch is fully pushed:

   `git log "origin/$("${COORDINATOR_SETTINGS_HOME:-$HOME/.agent-coordinator-settings}/bin/coordinator-current-branch")..HEAD" 2>/dev/null`

   Output should be empty for all session work.
2. If unpushed commits remain, push explicitly. If push fails, do NOT hibernate — stop and report.
3. Hibernate the machine (platform-specific — run only the one matching this machine, never both):

```bash
shutdown /h   # Windows
```

On Linux/Mac, the equivalent is a different command entirely — there is no cross-platform hibernate invocation:

```bash
systemctl hibernate   # Linux/Mac
```

Hibernate over shutdown: same zero power draw, but the machine resumes to its prior state instead of cold-booting. Lower blast radius if something needs attention.
