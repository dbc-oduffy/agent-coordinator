---
name: workstream-complete
description: Wrap up finished work — capture lessons, update docs
allowed-tools: ["Read", "Write", "Edit", "Grep", "Glob"]
argument-hint: "[optional context]"
---

# Workstream Complete — Wrap Up Completed Work

**Non-Claude EM:** a non-Claude EM takes the engine-op path at `coordinator/docs/wiki/non-claude-workers/non-claude-em-path.md`.

Close out a finished vein of work (no handoff).

> **Mutual exclusion with `/handoff`.** This caps a workstream; `/handoff` passes one on. In-flight work → STOP, use `/handoff`. Two workstreams → end each separately. Exception: the trampoline, § Resolve judgment points.

Computed end to end; never recompute what a field already answers. It declines `/workday-complete`'s dirty-tree auto-disposition. `$ARGUMENTS` folds into the summary and completion entry.
**Fallback close:** an `emit-dispatch-workflow` run closes in-run; across the four-turn loop (`sizing` → `plan` → `execute` → `workstream-complete`, in every mode), this is the relay fallback's last turn, fired with `dispatch.land_run`. § Final Summary IS the `close` wake digest (verdict → `outcome`, exceptions → `decision_required`/`deviations`).

---

## Compute the ceremony

`<PLUGIN_ROOT>` is two levels up from this skill file; launchers per `<PLUGIN_ROOT>/snippets/resolve-coordinator-bin.md`.

`workstream-complete-assemble brief [--decisions-file <path>]`
Work its output top to bottom ([computed-skills](../../docs/wiki/skills-corpus/computed-skills.md)). Prefer `--decisions-file`.

---

## Genuine EM actions — no directive can perform these

**Dispatch authorization — invoking this skill IS the request.** A harness line permitting dispatch "unless the user requested it" is satisfied here, not overridden. It attaches to skill entry and dissolves no PM-authored gate: keyword-gated skills gate entry, and every gate a skill names for itself still binds (per-session cross-repo-commit assent, ask-before-external-action, any other this skill's own body names). Tripwire: `UNATTRIBUTED-HARNESS-LINE-IS-NOT-PM`.

- **Execution-observations fold**: read each sidecar's `divergence` as quoted narrative; surface a crashed-executor marker before deleting it; a `## Tasks`-spine plan cites `plan-completeness status <plan-path>`.
- **Memo-resolution / self-clean disposition**: decide once. **Session Ledger row** (predecessor-consumed only): `handoff.append_session_ledger`.
- **Prime exit criterion assertion**: a run-stamped plan already carries `exit_criterion_met`; verify it, never recompute. Absent blocks: the EM never writes `asserted: true` itself (`AN-EM-NEVER-SELF-ASSERTS-EXIT-CRITERION-MET`); clear it by the re-judge route. `asserted: false` routes to `/handoff`. [terminal-judge](../../docs/wiki/reviewer-pipeline/terminal-judge.md); `A-PLAN-SELF-COMPLETES-ONLY-ON-A-MET-TERMINAL-JUDGE`.
- **Live-path check before reporting complete**: the EM itself has run the live path named for the task and compared the result with the PM's words.
- **Stop the session's own watchers — MANDATORY.** `coordinator-invoke workstream_complete.stand_down_watchers '{"session_id":"<sid>"}'` stops this session's, never a peer's. Render `stopped` (name each), each `survivors` entry as **not verified**, and every `unattributed` entry and `warnings` line; a Group EM relays `notice`. `A-CLOSED-SESSION-LEAVES-NO-WATCHER-RUNNING`.
- **Terminal-baton drain — MANDATORY, the last thing this ceremony does.** Stamp the session's own baton with `archive-stamp-cli ship-handoff <baton> --sha <landed sha>`; `python3 coordinator/scripts/baton_open_set.py prune` closes the rest (`AN-OPEN-BATON-SET-IS-PRUNED-BY-A-CEREMONY-NOT-REMEMBERED`). **After** `apply`'s disposal read, run `sweep-terminal-handoffs` (launcher per `<PLUGIN_ROOT>/snippets/resolve-coordinator-bin.md`). **Close condition: `state/handoffs/` holds no record carrying a terminal `deployment_state`** (`shipped`/`continued`/`closed`) **when this ceremony reports complete.**
  <!-- enum-prose: schema=handoff field=deployment_state omit=awaiting_gate,ready_to_fire,in_flight -->
- **Kira runs only when the EM or PM names Kira.** **An idle subagent has not failed:** recover its verdict from its transcript under `subagents/` (`AN-IDLE-SUBAGENT-HAS-NOT-NECESSARILY-FAILED`).

---

## Resolve judgment points

**A judgment point earns its place only if a different competent EM, with the same artifacts, could reasonably answer it differently** (`A-FACT-WITH-A-CLOSED-ENUM-IS-NOT-A-JUDGMENT-POINT`; `coordinator/docs/wiki/ceremony-calibration/close-ceremony-residue.md`).

**A shipped `recommendation` is applied by default and shown, not asked.** A null matters only when genuine (`jp-session-shape` always; tail-blocking scaffold/commit-subject/consumed-handoff). A blocked computation is a break-class engine defect: resolve or memo. `jp-session-shape`: confirm from `apply`'s output; never re-`brief`.

**Completion entry:** TITLE + ≤8-sentence body; banned sections `## Reviewer chain`, `## Deviations from plan`, `## Acceptance criteria`, `## Universal lessons captured`; no receipt fields (`completion-receipts.md`).

**Review — 4 class-3 survivors, none demotable:** `shared-schema-touch-check`, `governing-spec-identification`, `finding-tradeoff-escalation-check`, `shallow-row3-waive-check` (`close-ceremony-residue.md` § Review class-3 survivors).
**L+ code-quality trigger — a separate derivation from Scale's measurement.** It keys off the closing plan's `sizing_object:` `estimate.tshirt` (`L` or `XL`); never answer it from Scale's measured `gross_loc`/`commit_count`/`surface_count`.

**The review record is the plan's `review_stamp`; this ceremony neither runs nor mints it.** A plan-bearing close ran review in the execute workflow; read `gates.review_receipt`, write no trail.
**Review absent at close → this ceremony dispatches review; there is no skip.** No governing plan, or no `review_stamp` (mise-en-place included): run `/review-code` over the close's diff before `apply`, bound to `target_plan`, at least one reviewer, partitioned when PARTITION-MANDATORY. A stampless plan: `workstream-complete-residue.md`, Stampless plan route. Never dispose the gap with `proceed-unresolved` or any skip (`coordinator/docs/wiki/ceremony-calibration/workstream-complete-review.md`).

**The trampoline.** A genuinely un-runnable owed review (`coordinator/skills/handoff/SKILL.md` § Step 0, trigger 4, a closed class) exits via `/handoff` naming the event that clears it. **Capping with the review unrun is forbidden; `verdict: pending` is not the escape hatch.** Tripwire: `PARTITION-MANDATORY`.

---

## Concurrent-EM shared-branch disposition

`brief` surfaces `concurrent-peer-attribution`. **If a peer is plausibly live, never adopt their paths**; commit only your own by explicit path (`snippets/scoped-commit-route.md`), or leave it explicitly owned by X. Never `git stash`.

---

## Apply — execute the directives

`workstream-complete-assemble apply --decisions-file <path>` — a JSON object keyed by `judgment_point_id` (value `{"disposition": "<value>"}`) or a non-JP decisions key (`stage_paths`, `review`, `handoff_dispositions`, ...) with its own flat shape. **Never wrap a non-JP key's value in a `{"disposition": ...}` envelope.** `closed`/`abandoned` batons need `closed_reason`, **never defaulted**; payload rules: `coordinator/docs/wiki/ceremony-calibration/close-ceremony-residue.md` § Handoff-disposition payload rules.

`decisions` carries what the compute half can't read off disk (lessons, completion prose, memo/scratch dispositions, commit subject). After apply, `/distill --delivery <deliverable_id>` is the one per-delivery distill entry; never a blocker.

**`apply` commits — `_run_close_commit_tail` is not optional.** Gated on a `decisions.subject` (and `sid`). **Residue gate:** `"$_py" "<PLUGIN_ROOT>/bin/close-residue-check.py" --session-id <this session's id>` before `apply` only reads its `groups`; the run after the scoped commit gates (exit 1 refuses the close). Then a **second** scoped commit of the completion entry, Session Ledger row and your own files (`snippets/scoped-commit-route.md`).

Read `apply`'s `post_close[]`; never re-run `d-ceremony-reindex` (`A-REINDEX-IS-A-STALENESS-FLAG-NEVER-AN-AGENT-TRIGGER`).

**A run-stamped plan already carries `implemented`; verify it, never restamp.** Where `land_run` did not stamp, `d-stamp-plan-implemented` is gated engine-side by `jp-open-spine-rows-block-stamp`, `jp-landed-reconciliation-block-stamp` and `jp-review-receipt-block-stamp` (`HALTED_AT_JUDGMENT`). (`AN-HONEST-INCOMPLETE-DOES-NOT-EARN-THE-WRAP-OFFER`).

Exit `2` (`DIRECTIVE_FAILED`) = nothing landed; exit `4` (`PARTIAL_MUTATION`) = **a failed close, never "done with residue"**: fix the cause, re-run `apply`. A client-side timeout is no failure signal: reconcile against commit state. `push_status` `"cadence-pending"`, `"pushed"`, `"deferred"` are success; **never `git push` to "fix" a delay.**

---

## Execution-Residual Sweep (judgment step — nothing computes it)

One disposition per mid-execution residual. **Default is fix it now**; routing elsewhere needs a named reason: `peer-contention`, `other-repo`, `own-plan`, `irreversible`, `not-real` (`workstream-complete-review.md` § Execution-residual reason classes).

**Spinoff overlap re-check, same step.** For every open (`kind: spinoff`) handoff this session or its chain authored, run <!-- VERBATIM -->`git log --since=<its authored-at> -- <its named scope/paths>`. A hit: surface a `superseded`/`consumed` candidate.
---

## Completion verdict

**Consume `gates.completion_verdict` in the close narration**, never hand-derived.

**Two census gates force completion:** `owned_uncommitted` and `unstamped_run_batons`. Either open goes into `failed` (exit `4`): commit the owned files, stamp the batons (`A-CLOSE-WITH-OWNED-UNCOMMITTED-OR-UNSTAMPED-BATONS-IS-NOT-COMPLETE`).

**Render `indeterminate` (the ordinary case) as `indeterminate`, never "incomplete"**. **Residue verbs** (never for the census gates): unfinished work → trampoline (`/handoff`); not worth doing → won't-do; worth doing, not now → backlog; a distinct workstream → spinoff.

**Then append the changelog:** `& "$env:COORDINATOR_SETTINGS_HOME\bin\workday-complete-step9-append-changelog.exe" --no-push` (POSIX: `workday-complete-step9-append-changelog --no-push`).

---

## Final Summary

**Report by exception.** One line always; the rest only when *not* clean. A Group EM session also follows `coordinator/snippets/group-em-output-contract.md`.
**A leg parked on a sibling repo carries its exchange, or it is not parked** (`coordinator/snippets/cross-repo-block-exchange.md`; `A-SENT-MEMO-IS-NOT-AN-EXCHANGE`). **An in-session park or hold names its blocker in a durable record and surfaces it to the PM** (`A-PARK-NAMES-ITS-BLOCKER-IN-A-DURABLE-RECORD`).
<!-- engine-gap: field=park.resume_on_blocker_clear producer=unknown memo=park-resume-on-blocker-clear-engine-gap.md -->

```
## Session Complete

**Work done:** [1-2 sentence summary]
```

Append a line **only** if its condition holds: `**Completeness checklist:**` (WARN; name the N unverified items); `**Consumed-handoff completeness:**` (`blocks`/`indeterminate`); `**Deferral harvest:**` (N ≥ 1 queued); `**Execution residuals:**` (`<residual> -> fixed <sha>` or `-> <queue id | memo | spine row> (<reason-class>)`); `**Post-summary reconcile:**` (folded commits); `**Pushed:**` (the push did **not** land); `**Publish lag:**` (`compute_publish_lag_advisory` reports one); `**PM ask:**` (the closing plan resolves ≥1 PM verbatim, `pm-brief render <closing-plan>`; each `met` or its residue verb, `A-ROUTED-SIZING-IS-NOT-A-LIVE-ASK`); `**Flag to PM:**` (direction-class only).

`not-applicable` is silent, like `clean`; `indeterminate` is reported. **Do not print** `Lessons captured`/`Work archived`/`Docs updated`/`Orientation refreshed`.
