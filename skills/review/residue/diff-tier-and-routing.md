---
segment_id: diff-tier-and-routing
surface: diff
class: protected
order: 30
---

**`--surface diff` precedence — tier table before routing table.** The tier table decides Sonnet-vs-Opus (a single-subsystem diff with no domain signal routes to `code-reviewer` at Sonnet); the routing table fires only once it selected Opus. Applying `routing.md`'s Fallback Rule (unmatched signal → the Staff Engineer at Medium) first sends Sonnet-shaped diffs to an Opus persona, the violation `agents/code-reviewer.md` exists to prevent.

**Personas are Opus-only.** the Staff Engineer, the Game Dev Reviewer, the Data Science Reviewer, the Front-End Reviewer, the UX Reviewer, the Director of Engineering carry `model: opus`; dispatching one with a `model: "sonnet"` override is a doctrine violation. Sonnet-tier code review uses `code-reviewer`; Sonnet-tier mechanical analysis uses `security-audit-worker` or `doc-link-checker`.

| Situation | Correct tier |
|---|---|
| Single-subsystem code change (one feature, bug fix, refactor) | One reviewer: Sonnet-tier (no architectural call) `code-reviewer`; Opus-tier (domain-flagged, architectural, named-persona match) the matching persona. Known-target single-reviewer cases may use direct `Agent(subagent_type=...)`. **Never** a persona with `model: "sonnet"`. |
| Cross-subsystem code change (e.g., UE + Python pipeline) | Two reviewers (chatty: § A.3 wave): `--reviewers "<domain>,the Staff Engineer"` |
| Contested architectural change with ≥2 valid implementations AND PM authorized | `/staff-session` review-mode |
| "This is important", or auth/security/billing with a clear approach | One reviewer (auto-detects domain) |

- _Code change genuinely trivial?_ (typo, comment-only, single-line config bump) → No review; commit and proceed.
- _PM explicitly waived review?_ ("ship it", "skip review") → Exit; log in commit message or PR description: `review: skipped per PM direction YYYY-MM-DD`.

_See `${CLAUDE_PLUGIN_ROOT}/snippets/em-operating-doctrine.md` § How to Dispatch — `/staff-session` is PM-gated; ask first._
