---
segment_id: plan-preflight-check4-sufficiency
surface: plan
class: protected
order: 6
---

**Check 4 — Sufficiency (does the spine reach the prime exit criterion?)** _(independent of Checks 1, 2, 2b, and 3)_

If every chunk executes perfectly, does the falsifier go green? Estimate the distance the spine closes against the baseline-to-target distance the prime exit criterion demands (not divergence, `coordinator/docs/wiki/coordinator-tripwires/a-green-plan-is-not-a-delivered-plan.md`: right direction, wrong size). Verdict is one of `sufficient` / `insufficient` / `cannot-tell` — always stated:

- `sufficient`: the spine's delivered magnitude closes the baseline-to-target distance.
- `insufficient`: name the shortfall in the criterion's own units, e.g. "closes ~15 of the ~205 required."
- `cannot-tell`: itself a finding.

`insufficient` and `cannot-tell` are findings to apply in place, once, then continue; only an unsaveable plan is returned `UNSAVEABLE`, reason named (`A-REVIEWER-RETURNS-UNSAVEABLE-ONLY-WHEN-THE-PLAN-CANNOT-BE-SAVED`). Resizing upward via the `plan⇄sizing` return edge is never the default. Narrowing the prime exit criterion to fit the spine is
forbidden — that is the vacuous AC one altitude up.
