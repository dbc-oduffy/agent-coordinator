---
title: "Wiring table — a plan declares, part by part, what ran end to end"
created: 2026-11-07
status: active
---

# Wiring Table

The wiring table is the plan frontmatter key `wiring`, required for a runtime seam, a flat list of parts that each state whether the part ran end to end and what ran it. Delivered means it ran end to end; a part that exists and has passing tests is not thereby wired.

## Why existence is not delivery

A part can exist, compile and pass its own tests while nothing calls it, or while its tests enter through a fixture instead of the default invocation. The plan then closes as delivered and the PM later hears "we didn't actually wire it up". The single-seam tripwires (`seam-built-not-wired`, `a-mechanism-that-exists-and-one-that-is-called-ship-identical-bytes`, `a-fixture-substituted-for-the-production-entry-is-not-an-e2e-test`, `a-dropped-part-is-a-partial-close-never-done`) each name one failure; the list makes the plan declare all of them part by part. `seam-built-not-wired` is the first of these: a seam is built but nothing calls it. See also the [requirement register](requirement-register.md), whose `unwired` status the list refines.

## Schema

`plan.schema.json` defines the key, beside `capabilities`; items refuse unknown keys. The engine reads it (`coordinator_core/ops/wiring_contract.py`).

```yaml
wiring:
  - id: <part id>                    # keep unique within the list
    status: wired | not_built | blocked | off_route
    built_path: <repo-relative file> # required when wired
    runs_evidence:                   # required, non-empty, when wired
      - {path: <test or run that entered through the default invocation>, sha: <delivered commit>, dirty: false}
    blocked_on: <what blocks it>     # optional
    off_route_reason: <why>          # required, non-empty, when off_route
    consumes: [<seam>]               # each must be another part's produces
    consumes_external: [<plan-id>:<artifact> | <plan-id> | <repo>:<path>@<sha>]
    produces: [<seam>]
    produced_for_external: [<seam>]  # produces read outside this plan's parts
    consumer_test: <repo-relative test file>  # required when the part consumes another part's produces
```

The key is required for a runtime seam by plan-author and plan-reviewer; the engine still tolerates an absent key.

## What the engine does

- `delivered` is refused at the `implemented` stamp and in the delivery verdict while any part is `not_built`, `blocked`, or `wired` without proof. `off_route` is reported with its reason and never refuses.
- A `wired` part needs an existing `built_path` and a non-empty `runs_evidence`. An entry counts only when its `sha` equals the delivered commit and `dirty` is false. A bare string entry is refused `evidence-sha-missing`; a path under a fixture, stub, fake or mock directory, or named `conftest.py`, does not count.
- Every `consumes` entry must be some other part's `produces` in the same list, else `unfed-consumes` refuses the stamp. An entry also listed in `consumes_external` is exempt. On a plan created on or after 2026-12-12 (the date this refusal began), a `produces` no other part consumes is refused `unconsumed-produces` unless it is listed in `produced_for_external`; on an older plan it is reported, never refused.
- A part that consumes another part's `produces` names a `consumer_test`: an existing repo-relative test file that names the consumed entry, else `consumer-test-missing` refuses the stamp.
- `consumes_external` names a plan id (`<plan-id>:<artifact>` or bare `<plan-id>`) or `<repo>:<path>@<sha>`. The roadmap gate runs `roadmap.wiring_seams`: `external-unproduced` when the named plan's list has no part producing the artifact, `external-not-upstream` when that plan's baton is not upstream of the consumer's. A repo form is reported unchecked.
- The `implemented` stamp refuses an unclaimed or unbuilt register row. When `register_claims` cites a sizing with a register, a row no live spine row claims through `register_rows` is refused `unclaimed`, and a row whose claiming spine rows declare no `writes` that exist is refused `writes-absent`. The refusal names the row and points to `closed_partial`. A wiring part does not claim a register row.

## Rules

- Write the list for any plan with a runtime seam, and write `runs_evidence` from the run at the delivered commit on a clean tree. Green tests that never entered through the default invocation are the failure the list exists to catch.
- Cite `consumes_external` only for a seam you verified: plan-reviewer treats an unverified one as P0.
- Fixture and stub runs prove nothing; do not cite them.
- Each `produces` names its consumer, the part that `consumes` it; the caller path goes in the delivering row's body. That row's `acceptance:` carries the LIVE-PATH RUN: the exact command through the live entry point and its expected output. A plan with a runtime seam and no consumer or no such command is refused by plan-author and plan-reviewer; `wiring: []` is the positive claim of no runtime seam, its reason in the body.
- Delivered means it ran on the installed build (the resolved engine or the loaded plugin), not only the source tree.

## Agent paragraph

DELIVERY-MEANS-IT-RAN-END-TO-END: delivered means it ran end to end. A plan's `wiring:` frontmatter lists each part with `id` and `status` (wired, not_built, blocked or off_route). A wired part names its `built_path` and `runs_evidence` entries `{path, sha, dirty}` whose sha is the delivered commit on a clean tree; `consumes` must be fed by a `produces` in the list, `consumes_external` by a verified plan or repo seam; each `produces` names its consumer, and the delivering row's `acceptance:` carries the LIVE-PATH RUN command through the live entry point on the installed build. The engine refuses `delivered` otherwise. See coordinator/docs/wiki/planning/wiring-table.md.
