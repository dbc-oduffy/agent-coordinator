---
name: handoff
engine-role: none
description: "Save in-progress work for pickup."
allowed-tools: ["Read", "Write", "Bash", "Grep", "Glob"]
argument-hint: "[optional context]"
---

# Session Handoff — Save State for Next Session

**Non-Claude EM:** Use `ceremony.handoff` for `brief` and `apply` from the repository root.
Keep phase handles; read `ceremony.result` to resolve pending actions and verify
`ceremony_completed: true`. See [engine handoff](../../docs/wiki/non-claude-workers/non-claude-em-path.md).

## Handoff Lineage

**Predecessor is the baton this session was born with.** A CONTINUATION always has one; the
assembler resolves it, never the EM. Deflection kinds (`spinoff`, `goal-seed`, `roadmap-seed`)
carry `predecessor: none` by schema invariant. Spinoffs are PM-authorized forks only.

> **The baseline trigger is involuntary** — context pressure forcing a stop mid-workstream before
> the next action can land. Reaching for `/handoff` because the work *feels* like a good place to
> pause is the disqualifier. Workstreams end via `/workday-complete`, `/merging-to-main`, or
> `/quick-wrap`, never via handoff. **Four deliberate triggers also fire. 1 — the PM asks:** their
> ask IS the authority. **2 — parking:** the next
> action is blocked outside this session's reach (a PM decision, a sibling repo, a peer's landing)
> for longer than this session. **3 — plan→execute:** review-integration done and the plan is ready to execute. **4 —
> review-owed close** (§ Step 0): the owed review is un-runnable in this session for a reason on
> the closed class of un-runnable-here reasons, cited by name.

> **Continuation vs. fork.** This skill writes a *continuation*, the next phase of the same workstream
> included. A *different* mid-session topic for someone to pick up cold is `/spinoff`.

> **A `roadmap-baton`'s successor is a `roadmap-baton`** and inherits `stub_id`, `roadmap_id`,
> `blocks`, `blocked_by`, `sprint`, `wave`; the predecessor is superseded and archived in the same
> move; both halves or neither (`blocked_by` resolves by `stub_id`). Archive via
> `d6`'s supersession route (§ Supersession): `mode='supersede'` with `--continued-into` naming
> the successor; never hand-stamp `deployment_state: continued`.

`baton-assemble brief handoff` runs at entry and computes the spine (id inheritance,
frontmatter, `handoff_phase`, tracker refresh, predecessor archival). The brief, its open
decisions, the decisions-file template and the literal `apply` line arrive with this invocation.
Write your answers into the template at the named path and run the rendered line with `--title "<one line>"` appended, from the argument or the handoff's subject — `apply` refuses a missing, blank or placeholder title, and any unanswered `<CHOOSE: …>` or `<NOTE: …>`.

**The brief names the rung the lineage resolved from.** If this handoff is written from another
artifact (on plan→execute the source is the PLAN), stop and resolve that mis-link before running `apply`. Divergent `deliverable_id`s: the earliest artifact's id wins; name the survivor.

**`apply` is the single route out — never hand-execute the directive list.** If it cannot run, repair `PATH` and retry; still blocked, leave the draft at its target path and name it in the report.

**Never leave a scratch citation** (`DURABLE-OUTPUT-IN-SCRATCH-IS-PURGED-EVIDENCE`). Before any commit, copy each cited
scratch or scratchpad file to its kept home, cite the copy and commit a repo copy (`apply` commits only the handoff).
Then settle every folder this session made: save, clear, state what stays. How, with homes, lost files and
`scratch_citations` reports: [kept file homes](../../snippets/kept-file-homes.md).

No brief block in context means the entry hook failed open: run `baton-assemble brief handoff`
with no artifact-path, resolved per `${CLAUDE_PLUGIN_ROOT}/snippets/resolve-coordinator-bin.md`.

After `apply`, run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/baton_open_set.py" prune --workstream <ws>` so the minted successor's displaced predecessors close (`AN-OPEN-BATON-SET-IS-PRUNED-BY-A-CEREMONY-NOT-REMEMBERED`).

Once `apply`'s commit lands, refresh and republish the structural index if drifted:
`"$_py" "${CLAUDE_PLUGIN_ROOT:-<content-root>/coordinator}/bin/structural-index-refresh.py" --root <repo-root> --timeout 0`
(`resolve-coordinator-bin.md`).

Procedure detail arrives with this invocation from `coordinator/skills/handoff/residue/`. Never leave a parked baton `ready_to_fire` with `pickup_ready: true`.

**Live probes are inventoried (`A-SESSION-LAUNCHED-PROBE-IS-WINDOWLESS-BOUNDED-AND-INVENTORIED`).**
List every long-running or periodic probe this session left alive (pid, command,
bound) in the handoff; the successor stops each before its first action. Launch it
windowless, with a wall-clock and iteration cap, and Group EM admission before it loads the box.

**Owned workflow runs (`A-COMPACTION-CAN-KILL-A-BACKGROUND-WORKFLOW`).**
`coordinator-invoke workflow.session_runs '{"session_id":"<sid>"}'` inventories the session. If
unavailable, check known fires with `workflow.fire_status` and state the coverage limit.
Under `## Owned workflow runs` and in `owned_workflow_runs`, record the verified run id, status
and resume command (null when unavailable). Use `[]` for verified empty; omit unknown inventory
with no verified rows. Determine ownership from receipts. Rule:
`coordinator/docs/wiki/coordinator-tripwires/a-compaction-can-kill-a-background-workflow.md`.

**`d5` releases only the plan artifact-claim.** Before this session ends, run `session-claim-cli list-claims-by-session <sid>` and
release the `path\t<p>` lines it does not need with `session-claim-cli release-artifact-bulk --all`
(session ending) or `release-artifact-bulk --stdin` / `<path>...` (keep some); one path: `release-artifact artifact
<path>`. Recheck any path edited again after its safe-commit.

---

## Step 0: Trigger Check — Is Context Pressure Actually Forcing This?

Confirm at least one trigger fires and no NO-test trips. The PRIMARY question: can this session
still take its next action? If it can *and nothing outside the session blocks it*, you are
deferring, not handing off. If nothing fires, STOP and take the next action here.

**Two triggers skip this gate:** a PM ask, and a blocked next action (name
the blocker and the event that clears it in the successor's remit).

**On a box whose successor cannot be reached (a cloud session), context pressure is not a handoff
trigger at all.** Append what the post-compaction self needs to this session's baton
(`baton.carry_forward`; the advisory names the path) and continue the run. The two triggers above still qualify.

**Trigger 4 (review-owed close) is an instance of this same blocked-next-action skip, not a
second discharge.** It qualifies only when the
owed review is un-runnable in this session for a reason on the closed class that follows — a hard-stop oracle
disagreement, a quota-exhausted dispatch, a live peer's files this session must not touch, or the `review_scale`
gate unresolved on the row-4 brightline inputs where the per-owned-commit summation
is un-runnable here for a separately named external reason (not merely un-performed) — each with its clearing event outside
this session's reach. Name the blocker and that event in the successor's remit; no reason off the class.
**A successor session existing is not itself a qualifying clearing event:** that is
the outside fact (PM/reviewer-pool decision, quota reset, peer's landing) letting the review run. `/handoff` itself reviews nothing (`residue/065-does-not-review.md`); the successor runs the owed review at its own close.

**A parked successor's frontmatter is `deployment_state: awaiting_gate` plus a named gate —
`blocked_by` when a stub or handoff on the graph clears it, `gate_notes` when nothing on the
graph does — with `pickup_ready` false or omitted** (the scaffold hands you `ready_to_fire` + `pickup_ready: true`). A gate a human clears carries a `gate_evidence` leg of kind `human` with its
reason; where a check shows whether the condition fired, add a `probe-command` leg (repo key,
script plus args, what the output reads) — or, while the authoring verb rejects it, name the same three in `gate_notes`. Never author the clearer class. Authorization-pending is not a
gate; a parked baton stays legal only
when its blocker is a sibling repo's landing, a peer's dependency, or a PM product decision.

**An in-session park, hold or refire-once-X names its blocker, writes it to a durable record (handoff, queue row or plan row, by repo-relative path) and surfaces it to the PM.** Tripwire: `A-PARK-NAMES-ITS-BLOCKER-IN-A-DURABLE-RECORD`. Hold an engine run with `run.hold`, or the engine may refire it. No engine op resumes a park yet.
<!-- engine-gap: field=park.resume_on_blocker_clear producer=unknown memo=park-resume-on-blocker-clear-engine-gap.md -->

**Never append progress to a `status: claimed` predecessor body instead of
writing a successor.**
