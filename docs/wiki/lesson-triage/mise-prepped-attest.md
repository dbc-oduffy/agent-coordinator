---
kind: wiki
title: The mise-prepped attest
status: active
created: 2026-09-07
---

# The mise-prepped attest

`mise_prepped_by` / `_at` / `_sha` / `_findings` records that a plan cleared the mise-prep
authoring bar. This page is the **consumer** contract: how to read the four fields, and the one
rule every reader gets wrong.

The bar itself is what `mise-prep-gate` checks; the write half is the engine's op pair.

## The one rule

**The predicate is a recomputed `mise_prepped_sha`. It is never the presence of
`mise_prepped_by`.**

A reader that checks presence accepts a certification of a document that no longer exists. In a
chained `plan-blitz` → mise-prep → run world the stamp-to-fire window is wide **by construction** —
planning runs waves ahead of execution — so a stale stamp is the normal case, not an edge case.

## The shape, and why it is not a status

Four flat top-level fields beside `status`, mirroring `execution_authorized_by/_at/_sha/_note`
verbatim. Declared in `coordinator/schemas/plan.schema.json`.

**Status is a position; a certification has to survive the position moving.** A certified plan then
*executes*: the run advances it to `executing`, and `blitz_land` advanced it to `approved` before
that. A `mise-prepped` status value would be erased by the first legitimate advance — gone
precisely during the run it authorised. The rung above `reviewed` is already `approved`. This
repo has ruled the same way three times: `execution_authorized_*`, `review_verified_*`, and
`prime_exit_criterion`/`exit_criterion_met`.

This is settled and not re-openable.

## Four states, four different repairs

A reader resolves one of exactly four, and must name which:

| State | Shape on disk | What a consumer does |
|---|---|---|
| **CERTIFIED** | all four present, `_sha` equals the recomputed body sha | fire |
| **STALE** | all four present, `_sha` disagrees | do not fire — **re-gate**, then re-stamp |
| **UNSTAMPED** | no `mise_prepped_*` key | do not fire — run the gate and stamp |
| **MALFORMED** | some present, not all | do not fire — a hand-written stamp; the write op cannot emit this |

**STALE and UNSTAMPED are different words on purpose.** A reader told "not certified" re-stamps;
a reader told "the body changed after the stamp" re-gates. A consumer that reports absence when it
means staleness sends an author to the wrong repair, and the wrong repair here re-stamps a plan
whose defects were never re-checked.

Register for the report — one fact per line, the terse alternative, no override key:

    mise-prep: STALE — YYYY-MM-DD-example.md
      stamped  <sha-at-stamp>  <timestamp>  by <session>
      body now <sha-now>
      re-gate: <settings-home>/bin/mise-prep-gate docs/plans/YYYY-MM-DD-example.md

## How the sha is computed

The engine owns the recipe and it is pure and spawn-free:

    coordinator_core/frontmatter/primitives.py :: canonical_body_sha(file_text)
      = git_blob_sha1(frontmatter_body_text(file_text))

`frontmatter_body_text` is everything below the **second** `---` delimiter. **Frontmatter is
excluded, and that exclusion is load-bearing** — it is what lets the stamp survive its own write,
and survive every later `status` flip, `reviewer:` write and roll-up annotation. Only a material
change to the plan **body** invalidates a stamp.

Do **not** cite `blitz_land :: _git_blob_sha`. That one hashes the whole file, frontmatter
included, and a consumer using it reports every plan STALE the moment the stamp lands.

## Fire-time revalidation is ONE step, not two

Two staleness questions exist, from opposite directions: *has the certified body changed?*
(`_sha`) and *has the counted premise changed?* (`census[].command`, re-asked of HEAD). They are
**one revalidation step with two legs, and the legs are ordered**:

1. **Sha leg.** Recompute the body sha and compare. Pure, spawn-free, sub-millisecond.
2. **Census leg.** Only if the sha leg passes: re-run each `census[].command` and diff against
   `result`.

**Why one and not two.** They ask the same question about the same window, so two steps produce
two verdicts that can disagree and leave a caller deciding which wins — a judgment call, which is
the exact thing a hands-off run exists to have none of. Their order is forced rather than chosen:
the census leg spawns a process per declared command and the sha leg spawns none, so running the
census on a plan whose body already failed the cheap leg spends the box's budget re-measuring
premises of a document that is no longer the certified one. A composition with a forced order and
one verdict is one step.

**What each leg reports, because the repairs differ:** sha-mismatch → STALE, re-gate.
Census-drift → the premise moved, re-plan; a format-only DRIFT (same value, different formatting), one caused by the plan's own landed rows, or benign growth (ordinary tree growth that leaves the plan's decision intact) is EM-adjudicated and recorded as a named finding in the Phase 1 ledger; benign growth requires a one-line "decision still holds" reason, and any other drift re-plans. None is "the plan is not certified" without the
noun. A census leg that cannot close at all — `UNDECIDABLE` / `REFUSED` / `UNRUNNABLE`, per-entry
or rolled up — is neither: the sha leg is the load-bearing certification and the census leg is
best-effort, so an unclosed census does not block a fire. It rides the run as a named,
non-blocking finding, recorded in the Phase 1 ledger.

The gate itself never runs a census command — `mise-prep-gate.py`'s negative-spec says so, and
that is why the command is recorded rather than the answer alone. `mise-prep-run` does: it re-runs
each `census[]` command before stamping and refuses drift as `CENSUS-DRIFT`, never rewriting a
`result:`. A `mise_prepped` stamp still certifies the body sha only and makes no claim about census
freshness at fire time, which is adjudicated there via the benign-growth class above.

## `mise_prepped_findings` — the shape and its reader

An array of **spine row ids withheld at stamp time**: rows held back by an uncleared
`external_gate`, on either `requires:` value, each withholding its own row while the plan still
certifies. A `landed-work` row waits for a peer's landing; a `commit-in-owner-repo` row needs a
cross-repo commit dispatched under per-session PM assent (general-work and Group EM sessions are exempt). This field is where that work becomes
visible to whoever reads the plan, which is why the plan is never refused for carrying it.

    mise_prepped_findings: [C4, C7]
    mise_prepped_findings: []        # certified, nothing withheld

`[]` is a declared-empty, structurally different from an absent key — the same distinction
`writes: []` draws against an absent `writes:`, and the authoring bar's single rule applied to
its own output.

**Its reader is named, because a field nobody reads is a form being filled in.** The aggregate
execution baton reads it per constituent plan to build
the uncertified/withheld list it is required to carry **visibly**, so a partial fire names what
was excluded instead of reading as completion.

Two consequences of the shape:

- **Ids, not prose and not a count.** The ids point into the plan's own `## Tasks` spine, which is
  the record; a count would be a lossy copy of it, and prose would need parsing.
- **It never carries a defect.** A NOT-PREPPED plan is not stamped at all, so a gate DEFECT
  cannot reach this field. A non-empty value is a schedule fact — work waiting on somebody else —
  never a failure of the plan carrying it.

## Without a stamp writer

With no stamp writer, every plan reads UNSTAMPED, and UNSTAMPED already means do not fire. Do not
add a special-cased "op does not exist" pass — that would be building the override key the attest
exists to remove.

## All-or-nothing, and where it is enforced

The four fields are written together or not at all. **The plan schema cannot enforce it.** JSON Schema
cannot express a required-together rule. The rule's only home is the engine's schema validator,
`coordinator_core/frontmatter/schema_validate.py :: _cf_mise_prepped_stamp_quartet`, beside
`_cf_execution_stamp_required`. A partial quartet is a validation error there, so MALFORMED is what a consumer resolves for a stamp hand-written past
that validator, never one the write op emitted.

## The op pair

`plan.prep_gate` and `plan.stamp_prepped` are the engine's, registered in
`coordinator_core/ops/_registry_map.py` and reached through `coordinator-invoke`:

    coordinator-invoke plan.prep_gate     '{"repo_root":"<repo>","plan":"docs/plans/<plan>.md"}'
    coordinator-invoke plan.stamp_prepped '{"repo_root":"<repo>","plan":"docs/plans/<plan>.md"}'

`prep_gate` is the read twin — it runs the authoring bar and returns a per-class verdict, writing
nothing. `stamp_prepped` is the **only** writer of the quartet, and it refuses unless `prep_gate`
passes over the same bytes it is about to stamp, so a stamp cannot outrun its own gate.

**Dispatch resolves the published engine, never a live working tree.** An unstamped engine root is
refused at dispatch, which is a precondition failure and not a verdict about the plan — read it as
an engine-root defect and fix the resolution, never as NOT-PREPPED.

## Deliberately not here

- **No `mise-prepped` in the `status` enum.** Ruled; the reason is mechanical, above.
- **No write-side op in the plugin.** The write half is the engine's.
- **No attest on the baton axis.** Certification is per-plan; the aggregate baton rolls up.
- **No freshness window.** `mise_prepped_at` is a timestamp, never a predicate — a stamp minutes
  old over an edited body is exactly as stale as one from a month ago, and a max-age rule would
  invent a second, weaker answer to a question the sha already answers exactly.
