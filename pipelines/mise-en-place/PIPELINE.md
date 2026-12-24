# Mise-en-Place

> Referenced by `/mise-en-place`. This is a pipeline definition, not an invocable skill.

## Overview

Everything in its place before the fire gets lit. This pipeline front-loads all context gathering and planning so the execution phase is uninterrupted autonomous flow through a backlog of scoped work.

**Core principle:** Prep all context, lay out every step in a compaction-proof flight recorder, then execute the full sequence without stopping for permission. The PM authorized the run when they invoked this command.

**Anti-stall rule:** Once Phase 5 begins, NEVER pause to ask the PM a question, offer a choice, or wait for input. The base model's instinct to confirm is the enemy here — if you pause mid-run, the tail phase (shutdown/hibernate) never triggers, and the machine stays on indefinitely burning energy. Status updates are output-only; they do not expect or wait for a response. If you catch yourself composing a question between items, suppress it and proceed. The only exception is the "When to Stop" criteria below — genuine blockers, not comfort-check-ins.

### Tail Modes

The tail action after execution depends on how the PM invoked the skill:

| Mode | Trigger | Tail action |
|------|---------|-------------|
| **Standard** (default) | No special flags | per-wave commits + push, EM terminal commit (no `/update-docs`) |
| **Hibernate** | PM says "overnight", "hibernate", "shutdown", "go to bed", or similar | verify push, then hibernate PC (no `/update-docs`) |

**Default to standard.** If the PM doesn't specify a mode, run standard. Don't ask — the PM can always invoke `/workday-complete` separately afterward. The EM confirms the mode in Phase 4 ("Tail: per-wave commits + push, EM terminal commit — straight shot, work stays on branch").

**Standard/Hibernate is orthogonal to the run-level verdict.** Tail mode governs the machine action at the end of the run; it does not say anything about how much of the backlog got executed. § Phase 6 below governs that separately via the COMPLETE / CONTINUANCE terminal.

**Why no merge-to-main from mise-en-place?** This skill runs autonomously, often with the PM away from the terminal. Claude cannot verify all externalities — CI may fail, behavioral regressions may be subtle, colleagues may be affected. Merging unsupervised work to main violates the safety principle of matching blast radius to confidence level. The PM merges to main when they return, after reviewing the branch. Use `/workday-complete` or `/merge-to-main` interactively when the PM is present.

**Announce at start:** "I'm running `/mise-en-place` to prep and execute a straight shot through the backlog."

## What Mise IS NOT

Mise is not "plan-as-you-go autonomy." It is not a license to live-assemble specs or research a downstream contract mid-run — that requires EM judgment, reviewer dispatch, and PM alignment; it is session-EM territory, not autonomous-execution territory. A gated, once-built foundation wave (readiness criterion 2) is legal.

The coordinator system optimizes for first-pass correctness: planning happens deeply BEFORE the run, so executors only type. If a planned wave produces a decision/artifact that is still *undecided* and later waves depend on it for their own definition, the run is not ready for mise — it is ready for a planning session.

## When to Use

- You have 2+ items that are **mise-grade** by the readiness criteria below
- The PM wants autonomous execution of mechanical work with minimal interruption
- The PM wants the backlog cleared — whether they're watching, stepping away, or wrapping up for the day

## Readiness Criteria — All Items Must Pass

A mise-grade item meets ALL of the following:

1. **The decisions are made.** No open PM-level or architectural fork remains inside the item — acceptance criteria are explicit and verifiable. A Sonnet executor is expected to resolve local implementation detail (naming, ordering, mechanics) from a bounded spec; what disqualifies an item is an undecided *decision*, not an unwritten *line*. A PM-authorized plan does not need an enricher pass to clear this bar, and its stamp clears a NAMED open decision that carries all three of (a) an owning chunk, (b) stated settling criteria, and (c) a written obligation to record the rationale — that is decided-how-to-decide, a bounded spec. **The stamp is not a blanket exemption:** an unowned open fork inside a stamped plan still disqualifies the item, and a stamped-but-forked plan walking straight through this gate is the failure this qualification exists to stop.
2. **Downstream contracts are sequenced, not absent.** A foundation wave is legal, provided it is (a) built exactly once — no two items independently building the same mechanism, (b) sequenced first, and (c) closed by an explicit live gate before consumers fire (the nine-baton conductor's W0/W0.4 is the reference: the seam was built once, and the gate was a live smoke proving the mechanism reached a real consumer, not merely that files existed). What still disqualifies: a foundation artifact whose *content* is itself an undecided decision — research output, or "a wiki page that tells later waves what to build" where the what is not yet settled. The discriminator: **decided-but-unbuilt is legal; undecided is not.**
3. **Pure-executor agent type.** A Sonnet executor (or coordinator-inline) can complete it given the spec — not enricher, not reviewer, not staff-session, not live-MCP authoring.
4. **File footprint declarable and data-reachable.** Files-to-be-written can be named in advance, AND the data the change needs is confirmed available at the layer being changed.
5. **Verification is mechanical.** Tests pass, signatures match, AC checked off — not "the reviewer agrees."

## Don't Use When

The EM routes an item out of a /mise run — not the whole run — if it exhibits these patterns:

- **A foundation item whose output is itself an undecided decision** — research stubs, brainstorming stubs, or a reference doc whose content isn't yet settled. A once-built, gated foundation (readiness criterion 2) is NOT this pattern — don't conflate the two.
- **Mixed agent types in the planned waves** — enricher + executor + MCP-author together signals the work isn't ready.
- Items carrying an open PM-level or architectural fork — marked `Pending Review` or with reviewer findings not yet resolved into a decision.
- Vague, unverifiable acceptance criteria ("improves the system") rather than checkable ones.
- Items requiring `manage_*` MCP tools in a live editor — those need an interactive EM-driven flow.
- Only one item — use `/execute-plan` directly.
- Items aren't scoped yet — use `coordinator:plan` or `coordinator:brainstorming` first.
- Iterative PM judgment expected throughout.

**If any item fails, route it out and proceed on the remainder** rather than declining the entire run. A failing item is either decided-but-unbuilt (assign it to a gated foundation phase) or carrying an undecided fork (route out of scope with a named reason — planning session, /enrich-and-review, `/review` (plans) or `/review-code` (code), /staff-session, executor dispatch via `/delegate-execution`). Report the routing, not a refusal. Reserve an outright decline for when the routed residue isn't a coherent run on its own, or when routing an item would itself require a PM decision.


## The Process

### Phase 0a–2: Intake and sequence

Before creating the flight recorder: claim every baton on the invocation line (`pickup-assemble drop <path>` returns one judged un-mise-ready), gate each candidate on the readiness criteria, record every item's disposition in `state/mise-inventory/<YYYY-MM>/<run-id>.md` (frontmatter `run_id:` and `start_sha:`), then order eligible rows by dependency and file footprint into file-disjoint waves. Do this from the command text and the inventory scout's output; read no companion file for it.

### Phase 3: Flight Recorder — Compaction-Proof State

**This is the critical step.** Build a task list (TaskCreate) that persists through context compaction and allows the run to continue without re-reading everything. See `commands/mise-en-place.md` for the TaskCreate-availability fallback (same run, already covered).

Create tasks with this structure:

1. **Goal task** — titled with the full scope of the run, including:
   - What items are being executed (full list with identifiers)
   - That this is a mise-en-place straight shot
   - The tail mode: standard (per-wave commits + push, EM terminal commit) or hibernate (verify push, then hibernate)

2. **Per-item tasks** — one for each work item, with:
   - Item identifier and file path to spec
   - Key details from the spec (enough to execute without re-reading if compacted)
   - **Wave assignment** and **file footprint** (from Phase 2 — which wave, which files this item touches)
   - Verification criteria
   - **Tried and abandoned:** (initially empty — update during execution via `TaskUpdate` metadata field `tried_and_abandoned`. Format: "Tried: [approach] — Failed: [reason]". One line per attempt. Persists through compaction and prevents post-compaction repetition.)
   - Status: `pending`

3. **Tail tasks** (based on mode):
   - **Standard:** (no tail task — row checkpoints already commit + push; the EM's terminal commit lands the rest)
   - **Hibernate:** "Verify all pushes succeeded" — `pending`, then "Hibernate PC" — `pending`

**The flight recorder must contain enough context to resume cold.** After compaction, you may have lost the conversation but the task list survives. Write it like a handoff to a stranger. This is not only compaction insurance — it is the CONTINUANCE terminal's substrate (§ Phase 6): if the run stops at context pressure with backlog remaining, the successor's handoff resumes from exactly this record, so "resume cold" and "resume after a continuance handoff" are the same read.

**Anti-amnesia rule:** If you abandon an approach during execution, update the task's `metadata.tried_and_abandoned` field via TaskUpdate to include what you tried and why it failed BEFORE trying something new. After compaction, always read task metadata and descriptions (TaskGet) for "Tried and abandoned" notes before starting work — do not retry approaches that are recorded as failed.

### Phase 4: Confirm and Fire

Present the plan to the PM:

```
## Mise-en-Place — Ready to Fire

**Items queued:** [N items]
[Numbered list with identifiers and one-line descriptions]

**Sequence:** [any dependency notes]
**Tail:** per-wave commits + push, EM terminal commit — work stays on branch. PM runs `/update-docs` separately when ready.
[or: verify push + hibernate — overnight run, work stays on branch.]

**Estimated scope:** [rough sense of the run — "3 small items + 1 medium" etc.]

Ready to execute the full sequence. Proceeding.
```

The tail line is the EM's confirmation of mode — stated declaratively, not as a question. If the PM didn't specify hibernate, default to standard and move on.

This is a launch announcement, not a proposal. Output it and immediately begin Phase 5. Do NOT wait for a response — the PM may already be away from the terminal.

### Phase 5: Execute — The Straight Shot

Fire one background Workflow for the whole run from the inventory, minted by the spine emitter rather than hand-authored. Use script-first triage and measured admission; each settled wave commits once inside the Workflow. The EM reads no companion file for this phase.

### Phase 6: Tail — Close Out the Run

Run the backlog-exhaustion check first against the disposition ledger in the inventory record, then the closing tail (sentinel cleanup, verification, baton disposition, inventory archival); the emitted script's review wave covers the run diff. Report the run-level verdict resolved by the backlog-exhaustion check above — COMPLETE or CONTINUANCE. Both verdicts run the tail.

## When to Stop the Run

Apply the same judgment as `/execute-plan`:

**Stop and report when:**
- An item's spec is ambiguous enough that continuing means guessing at multiple points
- Verification fails structurally (not a fixable error, but an approach problem)
- An item's scope is significantly larger than the spec suggested
- A breaking change invalidates assumptions in remaining items
- 2+ items have accumulated workarounds suggesting the approach is off

**Do NOT stop for:**
- Routine fixable errors — fix and continue
- Minor ambiguity resolvable with one judgment call — make the call, note it
- A single item being harder than expected — push through
- Wanting to "check in" — the PM authorized the full run

**Non-failure early stop:**
- **Context exhaustion with backlog remaining.** Every row above is a failure; this one is not — its whole purpose is to give the benign, expected stop a sanctioned shape. Do not route it through the failure-framed steps below. Instead: run the full Phase 6 tail (§ Phase 6 above — anti-vacuity gate, diff freeze, end-of-run verification, tracker sweep, baton disposition, routing to the capping ceremony), let the backlog-exhaustion check resolve CONTINUANCE, and author the handoff CONTINUANCE requires. This is the sanctioned move for the large-run case, not the exception.

**If you must stop:**
1. Commit all current work — even partial progress — via the named wave-commit op (§ Phase 5, wave gate), scoped to the flight recorder's working set with one `--wave-path` per path. Never `git add -A`/`.`/`commit -a`: on a shared branch that sweeps another session's uncommitted files into this run's commit.
2. Update tasks via TaskUpdate with where you stopped and why, including which items remain.
3. Update any plan documents with current status.
4. Push is automatic via post-commit hook, but verify the branch is on remote.
5. **If hibernate mode was invoked:** Presume the PM is away. Hibernate the machine. The PM will see the incomplete run on the branch when they wake up. Incomplete work on a branch is safe — it's not on main, colleagues aren't affected, and it's better than leaving a power-hungry PC running overnight waiting for input that won't come.
6. **If standard mode:** Just stop. The PM will see the state in the task list and on the branch.

This failure-framed path is distinct from context exhaustion above: a genuine failure stops short of the tail, while context exhaustion still runs the full tail and resolves CONTINUANCE.

## Safety Boundaries

- **Never merge to main from mise-en-place.** Work stays on branch. The PM merges interactively after review.
- **Never use worktrees.** All executors operate on the same worktree. File-disjoint wave scheduling is the coordination mechanism. Worktree creation + merge overhead exceeds the time saved at agent execution speed.
- **Never hibernate without explicit PM request.** Hibernate mode is opt-in only.
- **Never escalate tail mode without PM request.** Standard → hibernate escalation is PM's call. Don't ask, don't suggest.
- **Hibernate is always safe on early stop.** If hibernate mode was invoked and the run must stop early, hibernate anyway. Incomplete work on a branch + hibernated machine is strictly better than incomplete work + machine running all night.
- **Commit after every wave.** Crash insurance. Executors never commit — a dispatched item's work is not done until the EM has committed it as part of its wave's single EM-serial commit (§ Phase 5, wave gate).
- **Write-ahead status on everything.** If the session dies, the plan shows exactly where execution stopped.
- **Push is automatic** via post-commit hook — crash insurance is always active. Verify remote state before hibernate.

## Integration

**Required workflow skills:**
- **`/execute-plan`** — Pattern for executing individual plan items
- Evidence before claims on each item — no verification claim without the mechanical check that backs it (see Phase 5 Haiku-verifier protocol above)
- **`/update-docs`** — NO LONGER auto-invoked. PM runs separately after `/mise` completes.

**Optional workflow skills:**
- Parallel dispatch patterns (file-disjoint constraint, same-worktree — see Phase 2 above)

**Called by:** PM directly — whether they're watching, stepping away, or wrapping up for the day

**Pairs with:**
- **coordinator:plan** — Creates the scoped items this skill executes
- **`/workstream-start`** — Often follows workstream-start when the PM reviews the backlog and decides to straight-shot it
