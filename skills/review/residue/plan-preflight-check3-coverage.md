---
segment_id: plan-preflight-check3-coverage
surface: plan
class: protected
order: 5
---

**Check 3 — Plan internal completeness (plan-coverage-checker)** _(independent of Checks 1 and 2)_

- Plan contains an audit/findings/issues table (any size) → **Run.**
- Greenfield design with no found-facts oracle → skip (agent emits `SCOPE-MISMATCH`); single-file mechanical fix, doc redesign, wiki rewrite → skip.

Skip is silent — no flag, no justification.
