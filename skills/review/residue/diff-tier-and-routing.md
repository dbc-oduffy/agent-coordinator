---
segment_id: diff-tier-and-routing
surface: diff
class: protected
order: 30
---

**`--surface diff` precedence — tier table before routing table.** The tier table decides workhorse-vs-frontier (a single-subsystem diff with no domain signal routes to `code-reviewer` at workhorse tier: `sonnet` / `haiku` / `gemini-helium` (Tiers 2/1 in `coordinator_core/agent_pipe/model-tiers.json`; explicit `agyModel="gemini-4-hydrogen"` or `"gemini-4-neon"` in `_EXPLICIT_STANDARD` as standard/workhorse override; `flash` / `flash_lite` in native `invoke_subagent`) / `zai-glm-5-3`); the routing table fires only once it selected the frontier tier (`opus` / `gemini-4-carbon` (`pro`; Agy EM default effort `medium` via `AGY_EM_EFFORT` in `model_tiers.py` and `agy-coordinator.py`) / `gpt-6.2-sol` / `grok-4.7` / `mistral-large-4`). Applying `routing.md`'s Fallback Rule (unmatched signal → the Staff Engineer at Medium) first sends workhorse-shaped diffs to a frontier persona, the violation `agents/code-reviewer.md` exists to prevent.

**`--surface diff` only — Personas are frontier-only.** the Staff Engineer, the Game Dev Reviewer, the Data Science Reviewer, the Front-End Reviewer, the UX Reviewer, the Director of Engineering carry `model: opus` (mapped per host to the family's frontier model: `opus`, `gemini-4-carbon` / `pro`, `gpt-6.2-sol`, `grok-4.7`, `mistral-large-4`); dispatching one with a workhorse override (`sonnet`, `haiku`, `gemini-helium`, `gemini-4-hydrogen`, `gemini-4-neon`, `flash`, `flash_lite`, `zai-glm-5-3`) is a doctrine violation (`GUARD-AGENT-MODEL-PIN`). Workhorse-tier code review uses `code-reviewer` (`agents/code-reviewer.md`); workhorse-tier mechanical analysis uses the relevant worker (`security-audit-worker`, `doc-link-checker`).

**`--surface diff` tier table:**

| Situation | Correct tier |
|---|---|
| Single-subsystem code change (one feature, bug fix, refactor) | One reviewer: Sonnet-tier (no architectural call) `code-reviewer`; Opus-tier (domain-flagged, architectural, named-persona match) the matching persona. Known-target single-reviewer cases may use direct `Agent(subagent_type=...)`. **Never** a persona with `model: "sonnet"`. |
| Cross-subsystem code change (e.g., UE + Python pipeline) | Two reviewers (chatty: § A.3 wave): `--reviewers "<domain>,the Staff Engineer"` |
| Contested architectural change with ≥2 valid implementations AND PM authorized | `/staff-session` review-mode |
| "This is important", or auth/security/billing with a clear approach | One reviewer (auto-detects domain) |

- _Code change genuinely trivial?_ (typo, comment-only, single-line config bump) → No review; commit and proceed.
- _PM explicitly waived review?_ ("ship it", "skip review") → Exit; log in commit message or PR description: `review: skipped per PM direction YYYY-MM-DD`.

_See `${CLAUDE_PLUGIN_ROOT}/snippets/em-operating-doctrine.md` § How to Dispatch — `/staff-session` is PM-gated; ask first._
