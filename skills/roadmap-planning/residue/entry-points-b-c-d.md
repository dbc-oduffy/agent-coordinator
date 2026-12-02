### Entry Point B — Pickup from `kind: roadmap-seed` stub (goal-seeded)

Run `coordinator-invoke baton.awaiting_gate_recheck '{}'` and read the seed's `origin_goal_id` goal file (PM-acked if a `goal_go` entry with `scope: goal` lists its `handoff_id`); a seed mixing gated and gate-free work splits via `baton.seed_split`. Stub scope = Phase 1 cluster seed; `run-id` = its `stub_id`; the 5+ floor does NOT apply. `in_flight` when Phase 1 begins, `shipped` at Phase 2 completion. Seed-split and multi-seed mechanics: the detail page.

### Entry Point C — Chain from `/shape` (ratified problem-set, `estimated_horizon: week`)

`docs/problems/<slug>.md` is `<input-corpus-path>`; each `## Problems` entry is a provisional Step 1.2 cluster; `## Out of scope` pre-populates DROP. The 5+ floor applies; fewer → likely plan-shaped, confirm with the PM.

### Entry Point D — Conform intake from a sizing-object (roadmap-routed)

A `state/sizings/<id>.yaml` with `route: pm-decision` + `xl_exit: roadmap`. Optional: the sizing lobby never gates a `roadmap-planning` invocation. Read it defensively as an extra Phase 1.1 inventory input; cite its path in `OVERVIEW.md`; no new frontmatter field.

The same sizing run in the background, with one approval gate, is `coordinator:roadmap-blitz`.
