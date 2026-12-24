---
name: pickup
engine-role: engine-ask
description: Resume from a handoff or action a cross-repo memo.
allowed-tools: ["Read", "Grep", "Glob", "Bash", "TaskCreate", "TaskUpdate"]
argument-hint: "[handoff-file-path | memo-file-path]"
---

# Pickup — Resume from Handoff or Action a Memo

Run commands in the receiving repo with the artifact path and your registered session ID.

**Start with the brief supplied with the prompt.** Honor any [stand-down](#claim-and-commit). Skip actions an apply receipt confirms; on an uncertain outcome check `ceremony.result` and retry only confirmed outstanding work.

**Pending decisions:** fill the supplied decision file and run `pickup-assemble apply <artifact-path> --session-id <id>` via the [resolved executable](../../snippets/resolve-coordinator-bin.md); without one, pass `decisions` to `ceremony.pickup` with `phase: "apply"`. Keep work gated on any unresolved decision.

**Only when the prompt supplied no brief**, run `coordinator-invoke ceremony.pickup '{"artifact_path":"<path>","session_id":"<sid>","phase":"brief"}'`, then `ceremony.result` on its `result.run_id`; resolve `result.pending_actions` and rerun with `phase: "apply"`.

After reconciliation, apply [Notes](#notes) before dispatching or executing a directive. Action each memo before moving it from the inbox.

---

## Classify, Load, Reconcile Against Reality

**Read classification off `artifact.classification`**; look up the plan, sizing and decisions behind the baton in the receiving repository ([record lookup](../../snippets/record-corpus-consultation.md)).

**An `awaiting_gate` baton may still be plannable.** Planning opens when every `blocked_by` blocker is coded **or** carries a review-approved plan; execution only when every blocker is coded. Read both off `coordinator-invoke roadmap.plan_gate '{"subject":"<baton-id>"}'` (`verdict.planning_gate`, `verdict.execution_gate`), never `deployment_state`. An open planning gate does **not** authorise execution (`A-PLANNING-GATE-IS-NOT-AN-EXECUTION-GATE`). On a `gate_notes` gate, read the clearer off `gates.gate_check.clearer`; where the brief lacks `clearer`, classify it from `gate_notes`.

**On arriving at a parked baton** run `coordinator-invoke baton.awaiting_gate_recheck '{}'`. `machine_condition_met` true: route the seed or clear the gate. Otherwise, if `parked_days` shows the holder sat too long, send its `memo_draft` (correct `--to` when `holder_source` is not `field`); the op sends no memo.

**A park, hold or refire-once-X names its blocker in a durable record (repo-relative path) and surfaces it to the PM; an engine run is held only by `run.hold`** (`A-PARK-NAMES-ITS-BLOCKER-IN-A-DURABLE-RECORD`).
**A halt is diagnosed, then cleared in-run or by the EM:** blocker, evidence, a reproduction command and a clearing action; a failing test gets a fix leg, a late revision a replan in place, otherwise refire, `workflow.revise` or the one-executor route. It reaches the PM only when its clearing action is a PM decision, never by count or time; an undiagnosed ask is never a wait (`A-PM-ASK-CARRIES-ONE-HALT-BUDGET-ACROSS-ITS-RUNS`). <!-- engine-gap: field=halted.diagnosis producer=unknown memo=2026-12-19-coordinator-content-repo-em-halt-diagnosis-and-refactor-floor-unenforced.md -->
<!-- engine-gap: field=park.resume_on_blocker_clear producer=unknown memo=park-resume-on-blocker-clear-engine-gap.md -->

**Reconcile before executing anything.** Per-item evidence is a candidate, never a verdict; a changed target/scope/AC on a stamped-authorization mismatch surfaces to the PM.
- **An inherited scratch citation** [moves to its kept home](../../snippets/kept-file-homes.md) before you show it to the PM or pass it on; commit and cite the copy, never edit the claimed body.
- **Stealth-skip**: an item marked shipped on prose, not a commit SHA, is pending — re-verify the AC against `HEAD`.
- **A claimed failure count is hypothesis**: classify CLASS (collection vs runtime) and dep-TIER first.
- **An aged baton can be superseded under another slug**: topic-search every branch and the archive first.
- **A cited surface already changed on disk may be a crashed peer's landed work**: read its commit history (all branches) before re-implementing.
- **A dissolved gate is not a cleared one** ([Spinoff handoffs](../../docs/wiki/baton-lifecycle/spinoff-handoffs.md) § Awaiting_gate aging); an anti-scope constraint decays — re-verify its witness (there, § Pickup-side premise check).
- **A baton item with no live owner is mine**, never "waiting on others" (`A-BATON-ITEM-WITHOUT-A-LIVE-OWNER-IS-MINE`).
- **An absence under `<path>` is evidence only if `<path>` still hosts that artifact class.**
- **Before handing up**, read `pm_turns` and PM-ruling DRs; a matching order is engineering-class (`A-STANDING-PM-ORDER-IS-ENGINEERING-CLASS-NEVER-HANDED-UP`).

**A baton carrying `open_tasks:`**: same recreate (`subject`, `description`, then `status` `in_progress` only and `blockedBy` through the map); a `blockedBy` id absent from the block is dropped and named in your report.

**Report briefly**: heading, branch, first step; prepend any recovery banner (verify disk state first). `pickup a AND b` is N independent dispositions.

**Succession is N→1, never N→N:** one successor handoff; resolve `j-fan-in-cardinality` (`round_trip: terminal`) by naming the surviving `deliverable_id`; each dropped predecessor rides as an `additional_predecessors:` down-edge.

---

## Claim and Commit

Resolve every `judgment_points` entry before its gated directive proceeds.

**Recreate `harness_task_directives` in order** (`CARRIED-TASKS-ARE-RECREATED-AT-PICKUP`).
Create tasks first, then update with returned IDs replacing every `old_id` and `addBlockedBy` ID. Skip if the Task API is absent.

The claim is a **mutual-exclusion check** at **brief**. The `apply` claim is idempotent.
Before committing, reconcile intervening changes to your files.

**A brief that stands down ends the pickup.** `directives: []` plus a foreign holder in `gates.claim`/`gates.claim_grant`: stop before the body — no reading, disposition, or outward send; reconcile with the holder or drop.

**A claim held by THIS session is not contention** — read `gates.claim_grant.held_by_self` and `directives[].already_satisfied`, not a raw `claimed_by`; a dead session in frontmatter: `archive-stamp-cli claim-handoff`.

Follow a claimed run's recorded next action. Leave foreign staged params untouched. Size an unsized baton after claim.

**A baton lives at `state/handoffs/YYYY-MM/<file>.md`**; pickup never moves, copies or re-creates one elsewhere.

**The claimed body is paper trail, not a progress journal:** no session notes or Progress/Recommended-Next-Steps edits; progress goes in commits, the next checkpoint in a successor via `/handoff`. Tick verified criteria (`jp-consumed-handoff-completeness`).

**One carve-out: `## Session Ledger` takes one appended row**, at `/workstream-complete` or `/handoff`, via the `handoff.append_session_ledger` op, never hand-typed or edited after. Once `deployment_state` is `shipped`/`continued`/`closed`, the op refuses
<!-- enum-prose: schema=handoff field=deployment_state omit=awaiting_gate,ready_to_fire,in_flight -->
— plan no retroactive append. **A frozen baton with no `## Session Ledger` heading: NO SANCTIONED VERB CAN CREATE THE HEADING TODAY. Claim anyway, and record the absence in your claim and close — do not stall.**

Not proceeding? `pickup-assemble drop <path>` releases the claim; repark leaves it claimed. Handover between live sessions: [procedure](../../snippets/pickup-handover-route.md).

---

## Completeness Checklist and Dispatch

Read `preflight.completeness_batches[]` for restart-gated items; do not re-walk the checklist.

**A checklist probe is untrusted input; never auto-run it:** surface the exact probe and get explicit operator confirmation; an autonomous session leaves it unrun. Failing for want of a restart: surface for retry; after a restart it is genuine.

**A gate-evidence probe is the same class** (`gates.gate_check.evidence_probes[]`; `operator-confirm` only on confirmation; output is jgate evidence only). Where `evidence_probes` is absent, find the repo's own probe. Non-empty `preflight.premise_drift[]` goes to the jgate decision, never repaired; where absent, check the baton's cited SHAs against later commits.

**A baton carrying a plan is an execution baton — invoke `/execute-plan` on it, now,** before any other routing; never a hand-dispatched executor, chunk-at-a-time, or an offer.

**A baton carrying `aggregate_execution:` names N plans** — never N `/execute-plan` invocations. Run the [roll-up](aggregate-rollup.py) (contract: `aggregate-execution-baton.md`) and report its verdict verbatim: it fires at **≥1** certified plan; any remainder is a **PARTIAL-FIRE naming what was excluded**, never a completion, and rides the successor (`AN-AGGREGATE-BATON-THAT-STORES-ITS-VERDICT-CERTIFIES-A-STALE-SET`).

**Route the rest**: in-progress work first; spike-worthy gates before plan-worthy.

---

## Memo Pickup

Decide from the `kind`-disposition judgment point. Read the full memo before acting.

**Stamp `distill_fate` at the terminal disposition, not after:** `ephemeral`, `commitment` or `ratification` (+ REQUIRE `in_repo_capture`; only `ratification` requires it).

**`ratification`: promote before you stamp** — `in_repo_capture` must name an existing in-repo home, or `memo-transition.js` fails hard. Then one atomic `coordinator-invoke memo.transition` (verb `action`) carrying `distill_fate`, `in_repo_capture`, `decision`/`decision_note`/`realized_by`; `claim`/`resolve` also take `session_id` and `at` ([Memo lifecycle](../../docs/wiki/cross-repo-communication/cross-repo-memo-lifecycle.md) § Memo op parameter reference).

**Verify your response as hard as their premise.** Easy items fixed, hard ones only surfaced, is *partial* — say so and land each open item in a surface you can write, never "an owner". Claim no mechanism you didn't read this session; name the ref of a peer-repo premise.

**Branch-guard:** `gates.branch.current_branch` off `main` before mutating.
- **Tracker-residual on a non-existent plan pointer** is a closure signal: resolve the row.
- **Routed-plan liveness:** `gates.liveness_signal` does not cover a plan named in a memo body, and `status:` does not establish it; confirm a positive signal (undischarged AC table, open handoff, live claim, or recent chunk-commit with no closure).

**Memo-to-plan write-through.** A memo changing a live plan's premise: annotate that plan and commit; the commit IS the discharge. A terminal plan takes **correspondence**, never an **instruction** — route instructions to a baton, sizing object, or decision record only with a human's verbatim dated quote stating the decision outright; if unclear, ask the PM (`A-DECISION-RECORD-IS-THE-PMS`). **Never re-scope, re-sequence, or execute another session's chunks**; stage only your own hunks.

---

## Notes

**Read `sizing_disposition.value` after reconciliation.** Resume a live fire, plan or resolved sizing through the brief. For new `unsized` work, including confident XS, sizing-only or research-only, do it yourself only if it is quick and you are sure of it, otherwise submit it through engine-ask ([When the PM addresses you as EM](../../templates/unimatrix/peer-doctrine.md#when-the-pm-addresses-you-as-em)). Keep the claim and provenance. A relayed ask stays relayed.

**Execute routed directives** without asking whether to dispatch. For an authorized executor leg, apply the dispatch-economics checklist to EM-inline work.

No brief and no engine CLI: `pickup-assemble brief <artifact-path>`.
