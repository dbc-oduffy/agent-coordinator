---
title: Terminal judge
description: The last stage of an execute run, the one reader that decides whether the plan's prime exit criterion is true of the tree, what it may read, and what its verdict does and does not move.
---

# Terminal judge

`coordinator:exit-criterion-judge` is the `judge` stage of the execute-review roster
(`coordinator/contract/review-roster-fragment.json`), ordered after the review wave. It returns
`terminal-judge-result` (`coordinator/schemas/review-stage.schema.json`). Its remit is in
`coordinator/agents/exit-criterion-judge.md`.

## What the judge decides

One question: is the plan's `prime_exit_criterion` true of the tree as it stands now? It judges
the outcome the PM asked for, not the process that produced it. Code quality and test adequacy
belong to the review wave. The judge never halts a wave and never edits.

It also runs `review.reachability` itself over base..worktree and records the call as its own
observation. The op runs
its doc and op checks by default: an unreferenced new hook or bin script is `unreachable` and fails
the verdict; a new hook in a repo with no hook-wiring surface is `undecidable` and is settled by a
LIVE-PATH RUN through its registering consumer, else `not_met`.

A session runs the judge prompt it loaded at start: a live leg for a judge-prompt edit runs in a
fresh `claude -p --agent coordinator:exit-criterion-judge` process
(`AN-AGENT-PROMPT-EDIT-IS-NOT-LIVE-IN-THE-SESSION-THAT-MADE-IT`).

On a register-bearing plan the judge returns a `register_rows` item per row; an unruled unclaimed
row, or a claimed row that is unmet or unwired, is `not_met`. See
[requirement-register](../planning/requirement-register.md).

Verdicts are `met` and `not_met`. The top-level `status`, `observation` and
`sidecar_path` are the fields the engine reads from the run record.

## Evidence order

The judge reads from the repo's artifacts, never from a summary, in three tiers:

1. The human's verbatims: the register source text, then the PM's words: the plan's `## PM brief`
   (`coordinator/bin/lib/pm_brief.py :: resolve`, falling back to `execution_authorized_note`), the
   sizing object's `intent` and `exit_criterion.accepted.pm_quote` or ruling.
2. The exit criteria, the prime exit criterion first.
3. The plan text, never outranking the first two.

Each source read is recorded in `pm_words_read[]`.

## The seam sidecar

The judge also reads the plan's seam sidecar, `<plan-stem>.seam.yaml` beside the plan, written by
the engine's `plan.seam_record`. It is artifact state, not a reviewer sidecar. Each blocking
finding or carve-out naming the plan is a lead the judge re-observes against the tree; a confirmed
one makes the clause `not_met`. The file's own `verdict` is never copied. A missing sidecar on a
plan carrying a `mise_prepped_sha` stamp is recorded as an `observed` item with
`provenance: judge`. The `terminal-judge-result` schema is unchanged.

## The denial list is the mechanism

The denial list is in `exit-criterion-judge.md`.
The list is the mechanism, not a courtesy. A reader that sees the executor's account of its own
work inherits the executor's inference, so its agreement is an echo, not a second observation.
Reachability needs no exception to the list: the judge makes that observation itself.
The independence this stage exists to provide is the absence of that prose. Related rules: the
author of a criterion is the worst producer of its evidence; a second instrument sharing an
inference is an echo; a patched verifier cannot judge its patcher; a falsifier can be blind to a
clause of its own criterion.

## Clauses and falsifier

`status` is `met` only when every conjunct of the statement is `met`, `observed[]` names a command
run or path read, and any recorded falsifier's `how`, run verbatim, matches `expected_when_true`.
The judge never authors or rewrites a falsifier. A falsifier that did not run to a verdict
(`error`) lets a `met` stand only when the result sets `differs_from_baseline: true`; with it
false or absent the verdict rules reject it, and a falsifier `fail` is always rejected.

## Evidence kind

`met` needs, per clause, an observation through the production entry point or a falsifier the
cell's own code did not author. A route-authored test, a presence probe, or a function-level proxy
never yields `met`; the clause is `not_met`, `reason` naming the missing observation.

## Unobservable clauses

An observation that cannot be made (a command denied with no recorded evidence, an input missing, a
proxy-only observation, a command error) makes the clause `not_met`, `reason` naming what could not
be observed; any `not_met` clause makes the verdict `not_met`. `reason` (one line) is required for
every `not_met`, and it is what the digest's `decision_required` carries.

An entry point whose reachability is undecidable is recorded in `reachability.undecidable` and
settled by a LIVE-PATH RUN; unsettled, it is `not_met` with `reason` starting `not wired up: `. A
hand landing (`halted.json`, `status: landed`) credits a row only with a LIVE-PATH RUN at or after
the landed sha. An absent op falls back to the hand click-path trace plus a caller-grep
of the diff's new entry points; a confirmed unreferenced one still forces `not_met`, an unsettled
one takes the same rule.

## Verdict effects

- `met`, with every surviving `mint` predicate satisfied, mints the review stamp from the run
  record; the plan's `implemented` flip follows that stamp inside the terminal commit.
- An unreachable entry point or a broken click path forces `not_met`, naming it.
- A `not_met` hands its `remnant` to an executor dispatch in-run and is re-judged (see
  [In-run remnant completion](#in-run-remnant-completion)); it stays `executing` only once that
  bounded round is spent.
- A delivery verdict that is not `PASS`, or any other engine refusal
  leaves the plan `executing`, with the reason in the digest. A delivery `FAIL` refuses even when
  the judge returns `met`.
- A judge `met` never overrides `jp-open-spine-rows-block-stamp`,
  `jp-landed-reconciliation-block-stamp` or `jp-review-receipt-block-stamp`. The verdict reaches
  `mint` through the run record, never through a parameter an EM could assert.
- `--override-reason` never reaches a `mint` predicate.

The refusal lives in the engine: a plan reaches `implemented` only through a review stamp, and
self-completes only on a `met` terminal judge.

## In-run remnant completion

A `not_met` is not terminal. The contract is
`coordinator/contract/remnant-completion-fragment.json` (prose in its `.md` sibling); the engine
implements against it.

- **Trigger:** `not_met` from the `judge` stage or the L+ ledger checker. A clause that could
  not be observed is `not_met`, so it is a remnant: the executor makes it observable.
- **The `remnant` object:** a `not_met` carries `remnant` when the gap is actionable;
  absent means the manual re-judge route. When present: exactly `gap` (non-empty string), `paths` (string[], at
  least one) and `checks` (string[], at least one); never on `met`. The judge stays read-only: it emits
  the object and never performs the work.
- **Dispatch:** the engine workflow hands the `remnant` to a `coordinator:executor` dispatch as its
  brief, never to the judge.
- **Loop owner:** the engine workflow owns the loop: remnant executor wave, re-judge, round cap
  (`max_remnant_rounds: 1`).
- **Re-judge:** one fresh judge at the new HEAD after the remnant commits (the `--rejudge` seam).
  Remnant commits pass the review receipt, and the `jp-*-block-stamp` predicates stay binding.
- **Fallback:** a `not_met` that persists after the round, or an emitter with no remnant wave,
  closes through the manual route below.

## Closing a plan whose run judged `not_met`

This is the fallback after the bounded remnant round, or when the emitter has no remnant wave. The
terminal commit stamps a `not_met` run truthfully, and `stamp-implemented`
refuses that stamp. When the cause clears (an engine fix lands, a denied leg's output is recorded
with `plan.tasks.mutate` `evidence-append` and the sidecar committed), re-judge:

1. Clear any external gate the fix discharged: `plan-tasks-resolve --clear-gate`.
2. `emit-dispatch-workflow --plan <plan> --rejudge --out <plan>.rejudge.workflow.mjs`, then fire it
   with `Workflow`: one judge at HEAD, run base taken from the stamp.
3. `python -m coordinator_core.ops.dispatch_emit.reverify_delivery record --result-json <task
   output>` writes the `criterion-rejudge` record from the harness output.
4. `review-stamp rejudge --plan <plan>`: a `met` record rewrites the stamp's criterion; anything
   else writes nothing and says why. Then `plan-status-transition stamp-implemented`.
5. A fix-forward commit inside this route (a falsifier form fix, a handoff caveat) touches a
   declared write after the stamped terminal commit, and `stamp-implemented` refuses on
   supersession. Run `--reverify-delivery` at a HEAD containing the fix, then a plain
   `review-stamp mint --plan <plan>`: mint reads the latest delivery supersession and re-bases
   `terminal_sha` onto its `head_sha`. Only if mint refuses: `record_superseding_review` over
   `<terminal>..HEAD`, then `review-stamp mint --superseding-record <that record>`.

A run that left no stamp at all closes through `review_mint.record_superseding_review` instead (a plan
with no run behind it: the judge-only stamp, next section). The tell is `review-stamp mint` refusing with
`delivery not run`. It needs plan-scoped test-runner and reviewer sidecars, each with `target_plan:` set by
the agent that wrote it, and either a delivery sidecar or the judge's JSON:
`record-superseding-review --plan <plan> --session-id <id> --base <sha> --head <judged sha> --from-share
--judge-result <judge.json>`. Pass full commit ids: a literal `HEAD` is stored as written, and the stamp turns
invalid at the next commit. Then `review-stamp mint --plan <plan> --superseding-record <record>`. On a shared branch each covers the
plan's owned-commit freeze (each commit diffed `<sha>~1..<sha>`), never the `commit_range`, which
sweeps in peers' commits.

## A plan with no stamp and every non-deferred row coded

A plan coded by hand or through single engine asks (including a halted run finished by hand) has
no stamp to re-judge and no trailer to mint from. It reaches `implemented` through a judge-only
stamp:

1. `emit-dispatch-workflow --plan <plan> --rejudge --out <plan>.rejudge.workflow.mjs` on a plan
   with no `review_stamp` and every non-deferred row coded emits a script with one
   exit-criterion-judge agent; fire it with `Workflow`.
2. `reverify_delivery record --result-json <task output>` writes the `criterion-rejudge` record
   carrying `run_base_sha`.
3. `review-stamp mint --plan <plan>` (optionally `--build-test <tests.sidecar>`) falls back to that
   record and writes the stamp, then `plan-status-transition stamp-implemented`.

Before step 1: resolve each landed row with `plan.tasks.mutate` verb `resolve`, disposition `coded` (an
em-discharged row still reads `open`; the last one moves the plan to `landed`), and on an M+ plan declare
`falsifier.requirement_scope`. Without it the record turns a judge's `met` into `not_met`
(`REQUIREMENT_SCOPE_UNDECLARED`). `sites_command` lists what the requirement covers, found by what runs, never by
which files already carry the fix; `roots` lists what the check reaches. A falsifier that is a command and not one
Python file reads `UNCHECKABLE`, which does not turn a `met` down: the judge rules on coverage.

The stamp carries `criterion.status: met` with its observation, `slices: 0`, `build_test` `pass`
or `not_run`, and **no `delivery` block and no `register` block**. Mint refuses a judge that is
`not_met`, an empty observation, a non-ancestor `head_sha`, an open row, or a
register gap.

## Status scope

A judge `met` closes the plan and, through the `implemented` flip's `deliverable.cascade_terminal`,
its baton and sizing, which move to a terminal `deployment_state`. The session stays open: its
out-of-work stays with `/workstream-complete` and `/quick-wrap`, which on a plan the
run already stamped verify the stamp and do not repeat it. The judge closes the plan and its baton,
and only the ceremony closes the work; a self-reported close is not a completed ceremony.
