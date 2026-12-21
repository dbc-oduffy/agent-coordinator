# Roadmap Planning — Residue

Detail moved out of `coordinator/skills/roadmap-planning/` when its resident weight was cut. The
skill body keeps every rule; this page carries the shape and rationale detail.

## Contact points

- `/handoff` and `/spinoff`: gate text is subsystem-named, never file-pathed (the schema rejects a path-shaped `gate_dependency`): baton dependency → `blocked_by` slug, prose → `gate_notes`.
- `/repo-setup`, `/workstream-start`, `/workstream-complete`: orientation, the `deployment_state=ready_to_fire` query callout and plan-doc update cover `kind: roadmap-baton`.
- `/workday-start`: Step 1.1 groups `kind: roadmap-baton` with spinoffs, clustered by `roadmap_id` when >3 per group.
- Hooks: `session.boot_sweep` archives consumed handoffs whose session is dead, covering orphaned roadmap stubs.
- Discovery: `bin/query-records --list-schemas`, `bin/lint-frontmatter --list-schemas`.

## Step 1.5.0 — research-depth assessment

Before Step 1.5.1's default solo scouts, assess whether the roadmap's ambition exceeds them. If ANY hit, recommend deep research to the PM:

- Framing uses "best in class", "state of the art", "cutting edge", "novel", or names a frontier reference system to match.
- ≥3 KEEP clusters touch the same novel domain.
- A cluster's topic is research-active (half-life of best practice <12 months).
- PM-stated ambition exceeds what current `docs/wiki/` + peer-repo wikis cover.

The EM sizes research by value class (corpus is the roadmap case) and fires `/research`: (a) replace solo scouts, (b) deep-research a subset, or (c) decline. Output lands under `state/roadmap/<run-id>/research-corpus/deep-research/<topic-slug>/`; OVERVIEW citations point at it, and the Phase 1.5 exit check accepts either shape. Declined or not triggered → Step 1.5.1.

## COORDINATOR-RESOLUTIONS.md entry

```
## Resolution N: <one-line>

**Conflict:** <cluster-A> says X, <cluster-B> says Y.
**Resolution:** <decision>. Overrides any conflicting stub language.
**Rationale:** <one paragraph>.
```

## Entry Point B and D mechanics

- B (a): `coordinator-invoke baton.awaiting_gate_recheck '{}'`; if this seed's `machine_condition_met` is true, route the seed or clear the gate.
- B (c): a seed mixing gated and gate-free work: `baton.seed_split {seed, gate_free: [items]}`; the new seed carries `split_from` and is `ready_to_fire`; the original keeps `awaiting_gate` with `split_into`.
- B: read `authoring_session`; its boundaries are ratified. Stub scope = Phase 1 cluster seed; Phase 1 refines it into sub-clusters. `run-id` = the stub's `stub_id`. Lifecycle: `deployment_state: in_flight` when Phase 1 begins; `shipped` (via `/workstream-complete`) when Phase 2 completes. Multi-seed: coupled seeds → one pass, one `run-id`; every baton's `covers:` traces to its seed stub id.
- C: Phase 1.5 applies; plan frontmatter inherits `problem_set: docs/problems/<slug>.md`.
- D: a sizing-object with `route: pm-decision` + `xl_exit: roadmap` (or legacy `route: roadmap`); read `intent` (verbatim), `estimate`, `scout_evidence`, `appetite`; Steps 1.1–1.4 run unchanged; if B or C also applies, take whichever matches the input shape.

## Stub frontmatter detail

`authoring_session` is path-shaped (`state/roadmap/<run-id>/sprint-<N>/`). `origin_session`, `origin_plan_id` are scalars. Step 2.4 verifies same-wave file-disjointness; `roadmap-number-stubs` does not. A single-consumer audit/spike folds as Phase 0 of its consumer's stub; standalone only for >=2 consumers. Stub-dedup canonical = first deliberate per-stub commit.

## Source-plan retirement stand-down wording

The stand-down cancels the owed review with a one-line reason naming the roadmap as replacement spine, e.g. "superseded by `state/roadmap/<run-id>/STUB-INDEX.md`; the stubs are the spine." This is not `coordinator/skills/handoff/residue/050-supersession.md`'s stand-down notice (an outbound memo, sent BEFORE its stamp).
