---
segment_id: plan-preflight-delta-scope
surface: plan
class: protected
order: 1
---

**Trigger — `--surface plan`:** a plan / design doc / RFC is ready for review (outgoing), OR a plan-review's findings have landed (incoming).

**Delta-scope on re-runs.** "Re-run mechanical pre-flights after material plan amendments" is a re-run trigger, NOT a re-run-everything trigger. On an *amended* plan, scope each checker to the delta:

- **prior-art-checker** — only if the amendment changed a claim, added a subsystem, or introduced a new external reference.
- **docs-checker** — only over newly cited or changed external APIs.
- **plan-coverage-checker** — when the oracle or slate table changed; the checker renames the prior sidecar (Phase 0) and the EM diffs the new one against it.
- **plan-reviewer** (XL lane only, lens suffix `plan-review-check`) — scoped to the amended sections, integrated via `review-integrator` before the pre-flights. A wording/typo amendment re-triggers none.

**A delta re-run writes the canonical path, never a delta-suffixed one:** one path per `(plan-stem, lens)` pair, `.coordinator-local/plan-sidecars/<plan-stem>.<lens>.md`; a `<plan-stem>.<lens>-delta.md` name is invisible to consumers: reject it. A re-run archives the prior sidecar by inserting `.<UTC-mtime>` before its final `.md`. Name the delta in the re-dispatch brief; a full re-run only when the amendment was structural.

Checks 1 and 2 fire independently. **Phase walk (`--surface plan`).** Phase 2.5 → 2.7 → (2.7b ∥ 2.7d) → 2.7c → 2.8, then dispatch, then Phase 3.5 → 3.7 → 4 → 5.
