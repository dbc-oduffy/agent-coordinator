---
title: "Requirement register — a source-document ask closes only when every row is met and wired"
created: 2026-10-09
status: active
---

# Requirement Register

The requirement register is the list of requirements an ask owes, carried on its sizing through
every stage. Every written sizing carries one, at every size: the PM's instructions, one row per
distinct instruction, quoted verbatim from the PM-turn log. Source documents add their own rows.
Close the ask after a coverage re-run verifies each row as met and wired or covered by a recorded
deferral or waiver. Only the PM can defer or waive their requirements. APM advice on inferred scope
is provisional and must be revisited when evidence changes. Routing alone leaves the ask open.

The coordinator plugin owns this contract and the schemas that refuse the bad states. The engine
owns every computation: the rollup, the cascade, the stall check and the prep-gate predicate. The
plugin carries no checker that recomputes register coverage.

## The ask is a ledger of parts

A part is a register row; the ask is the set of its parts. The names are the engine's, defined once in
`coordinator_core/ops/dispatch_emit/run_truth_contract.py` and adopted here verbatim:

| Concept | Name | Fields / values |
|---|---|---|
| Part | register row | `id`, `source_text`, `anchor`, `status` (`open, partial, met, deferred, waived, unwired`), `evidence: {commit, test, test_verdict}` |
| Close verdict | `close` | `outcome: done, partial, refused`; `open_parts: [id]`; `missing_receipts: [stage]` |

A part reaches `met` only when `commit`, `test` and `test_verdict` are all present. Dropping a part
yields `outcome: partial` with the row in `open_parts`, never `done`; a missing stage receipt is named
in `missing_receipts` and the run cannot close `done`. A `not_met` completion check carries its
remnant as `open_parts`, completed in-run. Tripwire: `A-DROPPED-PART-IS-A-PARTIAL-CLOSE-NEVER-DONE`.

## The register

`requirement_register` is an optional, closed, top-level block on the sizing object.

| Field | Meaning |
|---|---|
| `sources` | `[{doc, ref}]`, at least one. `ref` is `<repo>@<sha>` or an anchor. |
| `rows` | At least one row (below). |
| `unrelated_turns` | The field no agent writes: a turn is never classified out of the ask by a reason (§ A PM turn is an ask for delivery). It stays in the engine schema until the engine retires it. |
| `rollup` | Engine-written: `{open, partial, met, deferred, waived, unclaimed, unwired, coverage: {met, total}, computed_at}`. Never hand-written. |

Row fields: `id` (pattern `^[A-Za-z0-9][A-Za-z0-9._-]*$`), `source_text` (the requirement verbatim
from its source document), `anchor`, `surface`, `status`, `claimed_by`, `wired`, `met_by`,
`last_progress_at`, `ruling`.

- `surface`: `ui | api | cli | internal | visual`. It names which kind of entry the judge's
  reachability observation must reach for the row to count as wired. `visual` is wired when the
  artifact the PM looks at (a render, image, video or page capture) exists at a path the plan names
  and the judge opened it; `review.reachability` treats `visual` as `undecidable` for code entry
  points, so the judge's own artifact read settles it; an artifact it did not open is `not_met`.
- `status`: `open | partial | met | deferred | waived`.
  A freeze (code freeze, held slot, unavailable host) that removes the only leg able to prove a
  wiring row is reported to the PM as "wiring unprovable under this freeze"; the row stays open,
  never parked or closed, and no new status value exists. Tripwire:
  `A-FREEZE-THAT-REMOVES-THE-ONLY-PROOF-LEG-IS-REPORTED-NEVER-CLOSED`.

- `claimed_by`: array of plan-file paths. Empty means unclaimed. An unclaimed row is
  `open` until something meets it.
- `wired`: true only when the capability is reachable from the row's `surface`. "Wired" is the
  reachability standard of the judge's reachability check (`exit_criterion.click_paths`,
  `review.reachability`): the judge observes an entry of the row's surface reaching the capability.
- `ruling`: `{source: pm|apm, quote, ref, on}`. Required on every `deferred` or `waived` row; the
  sizing schema makes an unruled deferral unrepresentable.

## Method steps

A PM-stated ordered method is a set of instructions, not one: each step is its own register row
(the PM's instructions are register rows at every size). Tripwire:
`A-NAME-TRACE-PASSES-A-SUBSTITUTED-MECHANISM`.

- **Step row.** One row per step, `source_text` the step verbatim, `mechanism:` the PM's stated
  means for it (a step with no stated means records `mechanism: unstated`).
- **Mechanism trace.** Coverage and plan review require a mechanism line per step row: what the plan
  builds for that step, checked against the row's `mechanism:`. A step whose name appears but whose
  mechanism differs is not covered. A name-keyed search is not a mechanism trace
  (a reachability sweep that searches by feature name produces confident wrong negatives).
- **Deviation.** A substituted mechanism is a `deviation:` entry on the step row: the plan's
  mechanism, the reason, and a recorded APM or PM signoff (the plan-reviewer "ratified deviation").
  An unsigned deviation leaves the row open. It is a register-row marker, not the legacy
  `## Deviations` section of `plan-deviation-reconciliation.md`.
- **Inherited premise.** A plan chained on another plan (a successor, a follow-on wave) re-checks
  each inherited method-step premise against the register row's `source_text` and `mechanism:`,
  never against the predecessor plan's wording.

## A PM turn is an ask for delivery

Every PM turn the EM submits to a run is an ask for delivery; the EM drops chat before submitting.
"Unrelated" is not a classification any agent in a run makes, and no agent writes `unrelated_turns`.
A turn is presumed binding, its stated method and detail included, until a break-glass entry proves
otherwise. No agent in a run downgrades, narrows or rules a PM-asked part out of scope; an objection
goes to the EM as a break-glass entry, never as a unilateral call.
Tripwire: `A-PM-TURN-IN-A-RUN-IS-AN-ASK-FOR-DELIVERY`.

- **Ruling-bearing turn.** A turn that restates, refines or bears on a standing PM ruling (an accepted
  decision record, an APM ruling, a prior register row) is a register row whose `anchor` names that
  ruling.
- **Break-glass.** A turn leaves the ask only as a break-glass entry `{turn, quote, exit_case}`.
  `quote` is a span of the turn's text (a substring after the Coverage whitespace normalisation).
  `exit_case` is one of four: `bad_idea`; `not_doable` (a paid tool or material the agents lack, or
  project-rag down on a UE run); `unethical`; `unclear` (scope or delivery needs the PM).
- **Effect.** A break-glass entry never closes the turn. It halts the run and routes to EM+PM; the
  PM and EM resolve it, and the resolution lands as a register row or a ruling.

## Coverage

A register row's PM text binds every stage and persists until a later PM verbatim overrides it
(`A-PM-VERBATIM-IS-FULFILLED-OR-PROTESTED-NEVER-REWRITTEN`).

A sizing that carries `pm_verbatims` covers a turn when at least one register row's `source_text`
is a substring of that turn's `text`, after whitespace normalisation (runs of whitespace become one
space, ends trimmed). Register rows are the only cover: no `unrelated_turns` entry covers a turn.
Any other turn is **uncovered**. A sizing with
`pm_verbatims` and no register leaves every turn uncovered. A row whose text is in no turn is
legal: rows may come from other sources, and coverage runs from turns to rows only.

Outside a sizing, the same mapping holds per turn: a PM directive lands in a task or plan row in
the turn it arrives, and compaction carries each still-open one as its own line. Tripwire:
`A-PM-DIRECTIVE-LANDS-IN-A-TASK-ROW-THE-SAME-TURN`.

## Where it bites

The predicate is computed in one place, engine `coverage_gaps`, and consumed at each point:

| Gate | Behaviour |
|---|---|
| `sizing-assemble --write` | flags: a stderr line naming the uncovered turns, plus `register_coverage` in the result (it cannot refuse, because the register is written after) |
| `sizing-assemble --register` | refuses a register that leaves an embedded turn uncovered (covered means a register row, or a break-glass entry that halts the run; the break-glass validator is engine item E7); `--supersede` does not bypass it |
| `plan-completeness status` | flags: one `register: N of M PM turn(s) covered; K row(s) unclaimed` line, plus `rollup.register` in the ledger |
| judge evidence + terminal gate | the judge brief lists uncovered turns; `_register_gate` turns `met` into `not_met`, naming the first uncovered turn or unclaimed unruled row |

## Scout accounting and the minted plan record

The sizing skill's Step 0 brief carries the output of `pm-turns window`. The scout returns
`verbatim_accounting`, one entry per turn in the brief: `turn N: R<id>[, R<id>]` or a break-glass
entry `{turn, quote, exit_case}` that halts the run, plus proposed register rows. A report that misses a turn is
refused, never sized from; the `--register` refusal is the mechanical backstop.

`coordinator-doc-new --type plan --sizing-object <s>` on a sizing that carries `pm_verbatims`
emits `pm_brief: {source: pm-verbatim, ref: <s>}` and a `## PM brief` blockquote of every verbatim
in stored order. When the sizing also carries a register, it emits live
`register_claims: {sizing: <s>, rows: [<every row id>]}`, which the author narrows when splitting
an ask.

**Scout register shape.**

- `register_rows` holds rows of the form `{id, source_text, surface, status: open}`, with an optional `anchor`.
- `surface` is one of `ui`, `api`, `cli`, `internal` or `visual`. Use `internal` when none fits, for example a third-party system.
- The sibling field `register_sources`, a list of `{doc, ref}`, carries the register's top-level sources.
- `{sources: <register_sources>, rows: <register_rows>}` is therefore a valid `--register - amend` body as it stands.

_Source dated 2026-10-13; only its names were checked against current code._

## Spine citation

A plan-tasks row carries optional `register_rows: [<row id>]` (at least one, unique, the sizing row
id pattern). The plan-coverage-checker flags a non-deferred row of a claiming plan that cites no
claimed row, and a claimed row that no spine row cites. The ledger carries
`rollup.register: {sizing, turns_total, turns_uncovered, rows_unclaimed}` when the plan's
`register_claims.sizing` or `sizing_object` carries `pm_verbatims` or a register.

Worked case, observed 2026-10-27: the plan-author definition told authors to declare anchor premises and register rows, yet a run was pulled for undeclared anchor premises. The doctrine sentence did not bind, because the plan template had no anchor-premises key and its spine rows carried no register-rows slot. The remedy chosen was live template slots holding markers that the scaffold check refuses when left unfilled.

_Source dated 2026-10-27; not checked against current code._

## Shipped rule (sizing schema)

A register-bearing sizing at `status: shipped` requires every row to be either `met` with
`wired: true`, or `deferred`/`waived` with a `ruling`. An open, partial, unclaimed or
met-but-unwired row refuses the write. `status: routed` is unaffected: the register does not block
routing.

## Claims and the carry rule

A plan declares `register_claims: {sizing, rows}` (`rows` at least one id). The register is carried
by path, never copied: a seed or plan whose own `sizing_object` is a seed under a register-bearing
root sizing still names the root sizing here. A plan carries claims, never a copy of a row's
met/wired state; the row's state lives on the sizing.

DELIVERY-MEANS-IT-RAN-END-TO-END: a plan's `wiring:` parts (`wired`,
`not_built`, `blocked` or `off_route`; `built_path`, `runs_evidence`, `consumes`, `produces`) are judged
apart from register rows. A row is covered only when a live spine row claims it in `register_rows`
and that row's `writes` exist; an unclaimed row or one with no existing write is `not_built`.
See [wiring-table](wiring-table.md).

## The terminal stamp

A plan carrying `register_claims` cannot be `status: implemented` without
`review_stamp.register: {sizing, unclaimed, open, partial, unwired}`, written by the engine's
terminal commit, with all four counts 0.

- `unclaimed`: register-wide rows no plan claims and no ruling defers.
- `open`, `partial`, `unwired`: this plan's claimed rows.

Ruled deferrals and waivers are excluded from the counts by contract.

Consequence: no plan under a register reaches `implemented` until every row is claimed or ruled.
Claiming or ruling the whole register is therefore the first planning wave of a register-bearing
roadmap. The prep gate does not refuse on unclaimed rows (that would deadlock incremental roadmap
execution); unclaimed rows block `implemented` and `shipped`, and the stall check names them.

## The judge's register block and evidence order

The terminal judge ([terminal-judge](../reviewer-pipeline/terminal-judge.md)) returns an optional
`register_rows` list on `terminal-judge-result`:
`[{id, claim: this-plan|other-plan|unclaimed, status, wired, surface, observed_ref, ruling_ref}]`,
and records `register-source` among `pm_words_read.source` values.

Verdict clause: a `met` result is `not_met` when `register_rows` holds an `unclaimed` row not
deferred/waived with a `ruling_ref`, or a `this-plan` row that is not (`met` and `wired`) and not
ruled.

Evidence order, one order everywhere:

1. The human's verbatims: register source text first, then the PM's words (the plan's `## PM brief`
   copy, the sizing's `intent`, the accepted quote or ruling).
2. The exit criteria: prime first, then gated.
3. The plan text, read but never outranking the first two.

## One shipped writer

On a register-bearing sizing the register rollup is the only writer of `shipped`. The
plan-implemented cascade, the quick-wrap close and the goal key-result cascade never write it, and
goal ratification or landing marks the consumed seed `routed` only. The rollup is event-shaped (it
runs inside the terminal commit's cascade) and writes `shipped` when every row is met and wired or
ruled.

## The stall check

The engine computes the register stall check: stale rows, stuck plans under a register-bearing
sizing, and unclaimed rows. The workday-start, workday-complete, workweek-start and
workweek-complete commands each surface it. It reports and never writes. Nothing runs at session
start: no SessionStart hook, boot line, `session-start-*` script or pickup step reads the register.

## Seeding

A register is written by an engine writer (`sizing-assemble --register <yaml>` or an equivalent
op), never by hand-editing a sizing. The sizing skill names it for an ask built from source
documents.

## Replay fixture

The checked-in replay fixture carries row ids, statuses and wiring only. `source_text` is the row
id and its `sources` entry is neutral, because client requirement text never enters the shipped tree.

## Rows the register does not cover

A plan row whose requirement no PM brief text and no register row asks for is unauthorized scope
unless it is marked. Two `authorization` forms:

- a PM/APM signoff the row cites (a path or turn reference);
- `{source: em-inferred, rationale}` -- disclosure the PM reads, never self-ratification: the EM
  cannot ratify its own invention.

plan-coverage-checker Lens 9 reads the marking: an unmarked invented row yields INCOMPLETE with an
Unauthorized finding. Tripwire: `AN-INVENTED-REQUIREMENT-IS-UNAUTHORIZED-SCOPE`.

## Engine seam

Owner: the engine, `agent-klabauter`.

| Item | Ask |
|---|---|
| E1 | Predicate and vendor: `requirement_register.coverage_gaps(doc) -> list[int]` per § Coverage, pure; `SURFACES` gains `visual`. Vendor sizing-object, plan-tasks, review-stage and plan-completeness-ledger at their current versions. |
| E2 | `sizing-assemble`: the `--write` flag and the `--register` refusal per § Where it bites. A `pm-turns window` verb prints, as JSON, the `recent_window` that `--write` would embed for this session. |
| E3 | `coordinator-doc-new` `_scaffold_plan` emits `pm_brief`, the `## PM brief` section and `register_claims` per § Scout accounting and the minted plan record. A sizing with neither `pm_verbatims` nor a register produces byte-identical output. |
| E4 | `plan-completeness`: `build_ledger` adds `rollup.register`; `status` prints the coverage line. |
| E5 | Judge evidence and terminal gate: `JudgeEvidence.uncovered_turns` rendered by `execute_review.compose_criterion_judge` as "PM turns no register row covers"; `_register_gate` also fires on uncovered turns and on unclaimed rows with no ruling. Judge brief ranks evidence per the order above and hands the judge the register rows; the verdict rules mirror the schema clause. |
| E6 | One test per gate, then publish. |
| Shipped | The terminal commit stamps `implemented` only with all four counts 0 and writes `review_stamp.register`; the cascade writes each row's met, wired, met_by, last_progress_at; the rollup is the only `shipped` writer on a register-bearing sizing; the stall check computation and its op. A register writer (`sizing-assemble --register <yaml>`) validates against the sizing schema. The prep-gate predicate refuses a plan whose `register_claims` names a sizing with no register or a row id the register lacks, and a register whose deferred/waived row lacks a ruling; the plugin's `mise-prep-gate.py` is a forwarder and carries no bar predicates. |
| E7 | Break-glass validator: `sizing-assemble --register` refuses any `unrelated_turns` entry and accepts a break-glass entry only when its `quote` is a whitespace-normalised substring of the turn text and its `exit_case` is one of the four, halting the run on one; the schema gains the field; `--scout-register` stops auto-filing unquoted scout rows. Owner: `agent-klabauter`. |

## Failure shape the register closes

A sizing reaching a terminal status on its route's first artifact (a goal, a seed) is the failure
shape. The register makes delivery, not routing, the close. The sole-`shipped`-writer rule is
stated here.
