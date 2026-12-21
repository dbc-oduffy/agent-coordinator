# Completion receipts

A completion receipt is the per-baton record of what one `execute-plan` or `mise-en-place` run
concluded and who vouched for it. It is the run-end counterpart to the per-entry log described in
[completion-log-release-loop](completion-log-release-loop.md).

## What a receipt records and where it lives

One file per run per baton at `state/completion-receipts/<YYYY-MM>/<receipt_id>.md`: schema-validated
YAML frontmatter (`coordinator/schemas/completion-receipt.schema.json`), then a prose body covering
what concluded, what was observed and what remains. The frontmatter names the baton, deliverable,
plan, branch, run, commit range, level of effort, verdict, judge record and provenance.

## Who writes it

The engine, at the run's terminal commit, with no EM step. An EM never hand-writes or edits a
receipt. A receipt is append-only: no file is changed after its commit.

## Verdict values

- `agent-delivered` -- the terminal judge returned `met`; the `judge` record is non-null.
- `human-approved` / `rejected` -- an appended human act; `supersedes` and `approved_by` are non-null.
- `null` -- the run concluded without a met judge: `not_met`, `indeterminate`, a delivery verdict
  that is not `PASS`, a continuance item, or no plan to judge.

`superseded` is never written; a reader derives it from a later receipt's `supersedes`. The judge's
verdict effects are in [terminal-judge](../reviewer-pipeline/terminal-judge.md).

## Append-only approval

Human approval never edits the agent-delivered receipt. It appends a new receipt whose `supersedes`
is the agent-delivered `receipt_id` and whose `approved_by` names the human. The chain reads
oldest to newest.

## How dashboards and workday-complete read it

A dashboard reads the `CompletionReceipt` entity the engine emits, not the files on disk; workday-complete
reads receipts through the same emitted view when clustering the day.

## The workstream-complete meta-entry

`/workstream-complete`'s entry for a run links the receipts the run produced by `receipt_id` rather
than restating their verdicts.

## Why the verdict is not a baton field

Baton completion is a derived predicate, not a declared field. A verdict on the baton would
be a second, hand-editable source of truth. The receipt is the only place `agent-delivered` lives;
the rule is `AGENT-DELIVERED-LIVES-ON-THE-RECEIPT-NEVER-ON-THE-BATON`.
