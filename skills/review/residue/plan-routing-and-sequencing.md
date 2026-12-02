---
segment_id: plan-routing-and-sequencing
surface: plan
class: protected
order: 6
---

**Reviewer tier table:**

| Situation | Correct tier |
|---|---|
| Single-domain plan, or "this is important, I want it done right" | One Opus-persona reviewer (domain from routing table) |
| Single-domain refactor where a domain reviewer already covered the load-bearing concerns | One reviewer, no generalist (the Staff Engineer) backstop, **only when the findings demonstrably engaged the architectural layer** (abstraction boundaries, cross-system seams, the load-bearing design choice); a surface-only pass still warrants `--reviewers "<domain>,the Staff Engineer"`. |
| Cross-domain plan (e.g., UE + data pipeline) | Two Opus-persona reviewers ordered per § A.3: `--reviewers "<domain>,the Staff Engineer"` |
| Contested architectural choice with ≥2 valid approaches AND PM authorized | `/staff-session` review-mode |
| "the Staff Engineer feels heavy; route to code-reviewer instead" | **Not a valid row.** `code-reviewer` reviews diffs, not plans. The Opus review is the named persona, or none; the one Sonnet lens on a plan body is `plan-reviewer` (an accepted-XL step ahead of the persona, never a replacement; `skills/plan/residue/plan-corpus.md` **Full terminal** row). |

- _Plan is genuinely trivial?_ (one-line doc fix, typo, link repoint) → no review; proceed.
- _PM has waived review on a non-trivial plan?_ → exit; log `review: skipped per PM direction YYYY-MM-DD` in the plan frontmatter.

`/staff-session` is PM-gated; ask first (`${CLAUDE_PLUGIN_ROOT}/snippets/em-operating-doctrine.md` § How to Dispatch). Sequencing: SKILL.md § A.3.
