---
segment_id: plan-corpus
route: plan
class: protected
order: 880
---

- **None, and `scope_mode` is `feature`/`architecture`/`spike`** → produce the forced-articulation block before drafting tasks, surfacing its material items to the PM: **(1)** restate the problem(s) in the PM's vocabulary, falsifiably; **(2)** name your single biggest uncertainty; **(3)** flag any intent you inferred that the PM did not state.

## Branch C — Compose the plan body

_The four PM doctrinal lenses bind: time (agent-scoped only) / refactor>patch / PM-owned YAGNI / soon=now._

- _Scope mode declared?_ (prototype | production-patch | feature | architecture | spike | spec-dispatch | audit) → Pick one before drafting. Mode shapes review depth and the evidence bar.
- Capture the **prime exit criterion**: one sentence in the PM's own words plus a `derived_from` link to the sizing object. Run the baseline falsifier BEFORE authoring the spine: dispatch `coordinator:exit-criterion-falsifier` (C13) with the criterion and NOTHING ELSE; reject a report whose `## Clause coverage` names a clause no instrument covers. **The instrument OBSERVES artifact state the work leaves behind, never process residue.** **A criterion not observable in artifact state is the wrong criterion** — rewrite it, never add a chunk to make it observable (writing-plans.md § Prime Exit Criterion). Exit criteria name the plan's own targeted tests plus its acceptance oracle; a green fast/full suite is never the criterion.
- _Full-coverage check: does the task list cover the COMPLETE problem set, or only the slice fitting this session?_ → Run `plan-coverage-checker` Lens 1 before asserting coverage. ADR, lineage and docs chunks go under `## Distill pass`.
- _Plan will go through `coordinator:review`?_ → The reviewer's design lens is the prime exit criterion and its falsifier delta: does every acceptance fact resolve to either a falsifier leg or a spine row with a real disposition?
- Default to refactor when AI is the implementer and the patch lands in a patch-accumulating area.
- _The drafted spine carries 5+ candidate scope-cut rows?_ (disposition `backlogged`/`wont_do`, or `open` rows carrying `case_against` — a literal count over the spine's typed disposition fields, no judgment in the count itself) → the plan is mis-scoped: bucket the cuts, propose one spinoff per bucket (the `plan⇄sizing` return edge).
- Prose on how the plan gets executed (incl. `## Anti-scope`) → **name no execution vehicle**; the executing EM picks it (`coordinator/docs/wiki/em-operating-model/workflow-orchestration.md`). Tripwire: `A-PLAN-DOES-NOT-PICK-THE-EXECUTION-VEHICLE`.
- Wave shape depends on something unestablished → a **spike chunk before execution**. Plan mutates a shared symbol (state enum, gameplay tag, public field, exported signature) → Add a reverse-reference scan subsection listing every consumer.
- Declare `review_signals` first, from `coordinator/contract/review-signals.json`; an absent field claims no specialist or external-docs surface. Writes under a UE plugin or .uproject repo → `unreal` (`UE-TOUCHING-PLAN-CARRIES-UNREAL-SIGNAL`).
- Plan amends an assumption another live plan depends on → **Edit the body of every affected sibling in this same change.** Grep `docs/plans/`; add `**Amended <YYYY-MM-DD> by <this-plan-slug>:** <one-line change>` at its top; commit together. `supersedes:`/`predecessor_plan:` → **Append `**Superseded <YYYY-MM-DD> by <this-plan-slug>:** <reason>` to the top of the superseded plan in the same commit.**
- Plan retires a surface, path, flag, or mechanism some doctrine describes → a spine row adds its claim to `coordinator/contract/retired-claims.json`. Tripwire: `RETIRED-CLAIMS-REGISTRY`.
- Plan scaffolds a new autonomous skill / agent / command → apply the six-item skill-scaffold checklist before drafting: (1) a destructive-action prohibition block if it can write; (2) an out-of-scope list; (3) spinoff-schema awareness if it authors handoffs; (4) recheck-marker semantics if cadenced; (5) discovery-surface integration; (6) the **platform-vocabulary collision check on the invokable name** (platform commands, `commands/`, skill verbs).
- Width: interface-first chunk in wave 0; many small disjoint chunks with file-level `writes` (`A-SAME-RULE-TRANSFORM-OVER-N-FILES-IS-ONE-ROW`); `reads_at_head` by default, `consumes` only for real output consumption; critical path <= ~1/3 of rows; width < 3 needs `## Width rationale`. `A-REFERENCE-READ-DECLARED-AS-AN-ORDERING-EDGE-SERIALISES-THE-PLAN`; `A-SPINE-THAT-CHAINS-EVERY-CHUNK-CANNOT-BE-SCHEDULED-WIDE`.

---

| `plan` | **Full terminal.** Invoke `coordinator:review` immediately with a named Opus persona; do not ask the PM. **XL lane:** when the cited sizing object has `estimate.tshirt == XL` **AND** `xl_exit == accept_multi_session`, dispatch `plan-reviewer` and integrate it via `review-integrator` BEFORE the three pre-flights and the named Opus persona; a null `xl_exit` never fires the branch. The `plan-reviewer` brief names `docs/plans/<slug>.md` as the **first** `docs/plans/` citation. |

**Pipeline, `plan` route:** (1) UE project at M+ with a pre-planning slot occupant installed (example-game-repo: `game-dev:ue-corpus-checker`, project-rag semantic search) writes `corpus-basis.md` before Branch C (`coordinator/docs/wiki/planning/pre-planning-stage-slot.md`), (2) Branch B, (3) Branch C, (4) XL only: `plan-reviewer` → `review-integrator`, (5) `docs-checker` / `prior-art-checker` / **`plan-coverage-checker`** via `coordinator:review`, (6) named Opus reviewer applies every finding in place and verifies via `review-findings-ledger verify`. Non-XL runs 2, 3, 5, 6 (and 1 where it applies).

---
