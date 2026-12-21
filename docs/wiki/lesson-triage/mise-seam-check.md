---
kind: wiki
title: The mise seam check
status: active
created: 2026-10-08
---

# The mise seam check

A seam belongs to a set of plans, so no per-plan prep stamp attests it: two
PREPPED plans can collide on a write path, or leave a capability with no UI consumer. This check
certifies the set.

## The declaration

Plan frontmatter carries an optional `capabilities` list (`coordinator/schemas/plan.schema.json`).
Absent means undeclared. `capabilities: []` is the positive claim that the plan delivers no
user-facing capability. Each entry requires `id`, `statement`, `role` and `click_path`, and exactly
one consumer form:

- `ui_consumer: {plan: <path>, chunk: <id>}` (omit `plan` for a row of this plan);
- `ui_consumer: {shipped: <path>}`, a file tracked at HEAD;
- `ui_carve_out: "<the PM's own words leaving the UI out>"`.

It lives in frontmatter: the stamp hashes the body only, so declaring it needs no re-certification.

## Ops and finding classes

`plan.seam_check` is the read op (COMPUTE_ONLY); `plan.seam_record` is its write twin and writes the
sidecars. Params: `plans`, `phase` (`prep` | `fire` | `wave-boundary`), `named_set`, and at
`wave-boundary` also `landed_range`, `landed_rows`, `wave`.

| class | fires when | prep | fire | wave-boundary |
|---|---|---|---|---|
| `capability-without-ui-consumer` | the `ui_consumer` does not resolve, or `role`/`click_path` is empty | blocks | blocks | blocks |
| `capabilities-undeclared` | the plan has no `capabilities` key | blocks if `named_set`, else reported | blocks | reported |
| `unpromised-export` | a row `consumes:` a path no plan of the set writes and HEAD does not track | blocks | blocks | blocks |
| `writes-collision` | two plans declare the same write path with no `depends_on_plan` order | blocks if `named_set`, else reported | blocks if `named_set`, else reported | blocks if `named_set`, else reported |
| `missing-seam` | the out-of-set pass finds a gap between a plan of the set and an open plan outside it or HEAD | reported | reported | reported |
| `drifted-contract` | after a wave lands, a promised path is absent, or the landed range touched an undeclared path a remaining row writes or consumes | n/a | n/a | blocks |

A path written by a plan that the consumer names in `depends_on_plan` counts as promised, so it is
not an `unpromised-export`. An ordered collision pair is a declared order and is clean. A path
that every writing row of both plans lists under `appends:` is not a `writes-collision`; an append
against an in-place write still collides. A `ui_carve_out` passes and is recorded as a non-blocking finding carrying the carve-out's words.
Only blocking findings move the verdict; `per_plan` marks only plans a blocking finding implicates.

An unreadable spine is one `writes-collision` with `detail: "undetermined: spine unreadable: …"`.
Over the default set a collision is one record per (plan, path), `detail` listing every writer;
in a named set, one per pair.

## `named_set`

True when someone chose the set (plans or a roadmap given to `mise-prep-run`, the fire set given to
`mise-certify`, the plans of an emitted run); false only when `mise-prep-run` resolved its own
default set.

## Callers

- **Certification.** `mise-prep-run` runs the op at `prep` over the whole set after the per-plan
  gates and before any stamp. An implicated plan is not stamped and the run exits 1.
- **Fire time.** `mise-certify` runs it at `fire` after the sha and census legs.
- **Wave boundary.** The emitted run runs it after each wave's commit, over every plan of the run.
  On drift the implicated plans' undispatched rows do not dispatch and the wake digest carries a
  `decision_required`.

Callers print `SEAM-REFUSED` and `SEAM-DRIFT`, never a bare `REFUSED` or `DRIFT`. Each `seam:`
line ends with its route.

## Routing

`capabilities-undeclared` is authoring residue: `route: plan-author, declare capabilities`, served by
the residue-author workflow stage. A
`writes-collision` where every writing row only adds an entry to a shared registry file is fixed by
`appends:`; any other `writes-collision` between plans that are not both certified is fixed by an engine-minted
`depends_on_plan` edge, unless the edge would close a cycle (a collision between two certified
plans is owned by mise-en-place Phase 0; see Cross-certified ordering). A cycle, `capability-without-ui-consumer`, `unpromised-export` and an
unresolvable consumer are `route: coordinator:apm, scope`; an item with no correct answer goes in
the receipt's `Escalate to PM` section and its row stays unresolved. An author never invents a
consumer to clear a refusal, and `ui_carve_out` is never drafted: a proposed carve-out is an
`Escalate to PM` receipt line.

## Cross-certified ordering

A `depends_on_plan` edge is a plan-body edit, and a body edit voids the certification stamp. So
ordering between two already-certified plans is never a body edge: `plan.seam_fix` does not write
one, `/mise-prep` does not hand it to the EM, and no certified plan is re-certified to land one.

mise-en-place Phase 0 owns that ordering. It derives it mechanically from the plans' declared
`writes:` (certified data): of two certified plans that write the same path, the order is the
derived order, and the plans' stamps are untouched. No EM step is involved. The derivation is the
engine op `plan.overlap_edges` (compute-only; it writes no stamp or body), never a hand-rolled
scanner or edge writer in doctrine.

## The seam pass in mise-prep

`/mise-prep` runs the pass with no EM step.

- **In-set loop.** Rounds run `mise-prep-run --dry-run`; each round applies every machine fix its
  findings admit, then re-checks. A fixpoint is a round that changes no plan file. At most 3 dry-run
  rounds, then one stamping run without `--dry-run`. If round 3 still changes a plan file, the
  stamping run runs anyway and every finding still open is a receipt line under APM-routed or
  `Escalate to PM`, never a fourth round. A plan body is never edited after it is stamped, with one
  carve-out: a `plan.seam_fix` edge minted on an already-stamped plan carries its certificate across
  the write (`_carry_prep_certificate`).
- **Drafting.** `mise-prep-run` itself applies `plan.seam_fix`; the EM does not.
  `capabilities-undeclared` is drafted by the residue-author workflow stage it emits
  (`coordinator:residue-author`, Sonnet), up to 8 plans per agent, in parallel, `capabilities:` and
  row `appends:` only. The `ui_consumer` resolver in the re-check is the gate.
- **Out-of-set pass.** After the in-set fixpoint and before the stamping run, one lighter,
  non-blocking, capped, name-level check of open plans in this repo outside the set, and HEAD. It
  yields `missing-seam`, never moves the verdict and never certifies. Handling is tried first (an
  acyclic edge, a declared `consumes:` or `ui_consumer` onto an existing row); minting is the
  fallback.

The engine ops are `plan.seam_fix` (`{plans, dry_run?}`: mints `depends_on_plan` edges, reports a
would-be cycle in `skipped_cycles` instead of writing it, idempotent), `plan.seam_check` /
`plan.seam_record` with `universe: true` (non-blocking `missing-seam`, 50 findings plus one rollup),
and `seam.mint_batons` (`{flags, run_id, dry_run?}`: at most 5 batons plus one rollup, deduped on
`class|plan|path`).

## Append hubs

A row that adds one entry to a shared registry file declares that path in `appends:` and keeps it in
`writes:` (`coordinator/schemas/plan-tasks.schema.json`, the `appends` description, is the
authority). Two such rows do not collide; an in-place write to the same path still does.

## Receipt and mint bounds

A baton is minted
only for a `missing-seam` handling could not resolve, by `seam.mint_batons` on the engine's sizing mint path, never
`/spinoff`. It is staged, `minted_by: mise-prep-seam-pass`, with `origin_*`
provenance. At most 5 per run; the rest go into one rollup baton. The seam key is plan id, seam class
and target; an existing staged or open baton for the key mints nothing.

The receipt has four sections: in-set fixes applied, APM-routed, `Escalate to PM`, out-of-set flags.
Each out-of-set flag has exactly one line, and a flag with no line is a defect:

`seam <key>: handled | minted <path> | rolled-up <path> | already-minted <path>`

## The sidecar

`docs/plans/<plan-stem>.seam.yaml`, one per plan, beside it, validated by
`coordinator/schemas/seam-check.schema.json` and overwritten on each run. The EM commits prep
sidecars with the stamps; later ones ride the run's terminal commit. The terminal judge reads each
open blocking finding and each carve-out as a lead to re-observe against the tree, never as an
inherited verdict. A missing sidecar on a stamped plan is recorded as observed, not as clean.

## What the check cannot see

- Symbol-level exports: it reads declared paths, not what a file exports.
- A false `capabilities: []`: only a reader of the plan can falsify it.
- Cross-repo seams: a sibling-repo `consumes:` is its `external_gate`'s. Open plans in this repo
  outside the set are seen by the out-of-set pass, at name level only.
- Wiring that is not a UI: the only consumer forms are a UI plan row, a shipped file, or a carve-out.
