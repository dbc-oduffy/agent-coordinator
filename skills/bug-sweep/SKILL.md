---
name: bug-sweep
engine-role: none
description: "Codebase bug hunt: fix AI-fixable bugs, defer the rest."
allowed-tools: ["Agent", "Read", "Write", "Edit", "Bash", "Grep", "Glob", "Skill"]
argument-hint: "[path]"
---

# Bug Sweep — Systematic Codebase Bug Hunt

Fix everything AI-fixable in-session; defer human-dependent bugs. **Not for:** recent-commit
review (`daily-code-health`), architectural debt (`weekly-architecture-audit`), one known bug.
`$ARGUMENTS`: optional scope path (default full codebase); announce the scope.

## Phase 0: Scope and Pattern Selection (YOU do this)

- `bug-sweep-probes detect-stack [path]` → `language_files`, `test_dirs`, `config_files`.
- **`DOCS_VERIFY`** — compiled/opinionated stack → `true` (enables Track C, makes Phase 3.5
  mandatory); TS/JS/Python → `false`. Calibration: wiki.
- Select Pattern Library patterns per stack (universal always apply).
- Define 3-6 search chunks by directory/system (architecture atlas, else `DIRECTORY.md`).
5. Hot-zone rank: `query-completions --since "30d" --where "nature=bugfix" --format json` by
   path-prefix; hot chunks first, a bugfix in the last 7 days deprioritizes. Record to
   `state/bug-sweep/{run-id}/hot-zone-ranking.md`; skip on empty.
6. Identify the test runner (Track B); read state/lessons/ for project patterns.
7. Run ID `YYYY-MM-DD-HHhMM`; create `state/scratch/bug-sweep/{run-id}/` and `state/bug-sweep/{run-id}/` (the durable record).

## Pre-Dispatch: Verify Backlog Against Current Code

Run `backlog-grind-assemble brief bug-sweep`. Empty/all-closed `state/bug-backlog/` → Phase 1.
Open entries → resolve `j-bug-sweep-pre-dispatch-verification-due`. If verifying: 
<!-- VERBATIM -->`git log --since="1 hour ago" --remotes='origin/work/*' --oneline` non-empty →
Sonnet verifier (re-verify at Phase 1 launch via
<!-- VERBATIM -->`git log --oneline -- <file>` since its read SHA); else Haiku. One agent per
system checks each cited `file:line` against HEAD and
<!-- VERBATIM -->`git log --oneline -5 {file}`: `still-open`/`already-fixed`. Record dropped IDs + SHAs to `pre-dispatch-already-fixed.md`.

> **Do not ask whether to dispatch** — invoking this skill IS the request; it dissolves no gate this skill's body names.

**Before fixing any P0/P1**, read the cited code (yourself or via a verifier), not the agent's paraphrase.

## Phase 1: Search + Test (dispatch leaf agents, parallel)

**Track A1 — Mechanical Pattern Grep** (YOU, <30s): `TODO`/`FIXME`/`HACK`/`XXX`/`BUG`, empty
catch/except, stack patterns across all chunks; feeds A2.

**Track A2 — Semantic Analysis** (one Sonnet per chunk; give file list, patterns, A1 results, hot-zone ranking). Prompt, verbatim:

> Cast a wide net. Report bugs AND code smells — both are worth fixing; false positives are cheap,
> missed issues expensive. Use P0/P1/P2 severity ONLY — no P3, 'info', or 'defer' tiers; a smell
> fixable in under 5 minutes is P2. Write complete findings to `{scratch-path}` with the Write tool;
> return only a brief summary.

Each finding: severity, confidence (HIGH/MEDIUM/LOW), file:line, description, AI-fixable-or-not.
Scratch: `{chunk-name}-phase1-sonnet.md`.

<!-- engine-gap: field=directives[d_bug_sweep_track_a2_prompt].fields producer=unknown memo=engine-gap-markers-name-a-memo-that-was-never-filed.md -->

**Track B — Test Suite** (EM runs and records results): **Cloud session** — skip the grant and this
track, report `suite: not-run (cloud)`, prove each fix with its covering tests.
Else Tier-U-gated: ask the PM with `backlog-grind-assemble brief bug-sweep`'s exact ask text
(`j-bug-sweep-tier-u-grant`; must name the suite/Tier-U). Granted → `backlog-grind-assemble
apply bug-sweep --decisions-file <path>` (`{"j-bug-sweep-tier-u-grant":"granted"}`); declined →
skip, report the decline. Recheck `tier-u-grant-cli check` live before firing (exit 0 grants, 1
halts). Run the suite via Bash and capture its exit status and output once. If the suite supplies
a pytest JUnit XML report, parse it with Python's `xml.etree.ElementTree` to identify failing and
errored cases. Otherwise use pytest's short test summary to record exact failing node IDs where
available. Keep the log path with the result. A nonzero exit without usable test results is an
execution failure with unknown test counts.

**Track C — API Documentation Verification** (`DOCS_VERIFY = true` only): one
`coordinator:docs-checker` per chunk (`model: "sonnet"`, sidecar path from the brief), against
Example-game-repo-docs (UE) or Context7. `INCORRECT` → P1. `UNVERIFIED` + zero RAG hits on a UE-naming
symbol → P2; from server unavailability → drop. Scratch: `{chunk-name}-phase1-docschecker.md`.

**Before Phase 2:** <!-- VERBATIM -->`ls state/scratch/bug-sweep/{run-id}/`; re-dispatch once per missing chunk, then proceed.

## Phase 1.5: Churn-Gated Findings Verification (conditional)

**Gate:** `git rev-list --count <last-sweep-sha>..HEAD -- <chunk-paths>` (`state/bug-backlog/.meta.yaml`
`last_sweep_commit:`) > 200; else Phase 2. One Haiku verifier per chunk reads each
P0/P1 `file:line`, returns `still-present`/`already-fixed`/`pattern-shifted` into
`{chunk-name}-phase1.5-verification.md`; Phase 2 considers only `still-present`.

## Phase 2: Triage (YOU do this)

Read all Phase 1 findings (`DOCS_VERIFY = true`: merge Track C first).

**Categorize** into **Fix now** (default), **Backlog** (only genuinely blocked: human
verification, plan session, intent-ambiguous logic — never "low confidence," a code smell, or
under 10 minutes), or **False positive**. "Needs runtime confirmation" never backlogs a free, safe
fix: apply it, note "fix applied; runtime confirmation deferred."

Output: lists by file, duplicates merged, plus `state/bug-sweep/{run-id}/phase2-fix-now.json`
(Phase 4's diff gate): array of `{"id","file","line","severity","description"}` (min `file`).

## Phase 3: Fix (dispatch Sonnet executors, parallel)

No-ask rule as Pre-Dispatch. Sonnet executors grouped by file/system, each given its findings,
source files, per-fix acceptance criteria, and this contract, verbatim:

> Fix the listed bugs. For each: read the cited line range; decide whether the code is in the buggy
> state described OR already fixed. Already fixed → report `no-op — already in HEAD` and SKIP without
> editing. Buggy → apply the fix and re-read to verify the edit landed.
>
> **Do NOT apply an edit that produces byte-identical content** — that is a false-positive
> finding, not a fix. Write a brief summary to `{scratch-path}` using the Write tool,
> distinguishing `fixed` vs `no-op — already in HEAD` per finding.

<!-- engine-gap: field=directives[d_bug_sweep_phase3_executor_prompt].fields producer=unknown memo=engine-gap-markers-name-a-memo-that-was-never-filed.md -->

**Post-fix:** re-run the suite yourself (same grant, recheck `tier-u-grant-cli check`, no second
ask); a newly-failing test → revert that fix, backlog "regression introduced." Track B declined, skipped or cloud: run each fix's covering tests.

## Phase 3.5: Post-Fix API Verification (YOU do this)

Mandatory if `DOCS_VERIFY = true`. Over
<!-- VERBATIM -->`git diff --name-only`, dispatch one `coordinator:docs-checker` (sidecar path from
the brief) for INCORRECT and suspicious-UNVERIFIED claims only. `INCORRECT` in a fix → `git checkout -- {file}`, backlog with the
verdict. Zero-hit UE-naming `UNVERIFIED` → flag, don't block.

## Phase 4: Report and Commit (YOU do this)

0. **Mechanical diff gate:** `bug-sweep-probes verify-diff --fix-now
   state/bug-sweep/{run-id}/phase2-fix-now.json` — non-empty `missing` = a `no-op` claimed a fix: list as **Zero-diff fixes**.

1. **Commit fixes** — never `coordinator-safe-commit`: pass each path
   (<!-- VERBATIM -->`git diff --name-only`) as a `--wave-path` to `backlog-grind-assemble apply
   bug-sweep --wave-path <path>... --granularity per-wave --message "bug-sweep: fixed N bugs
   across M files"`. **`--message` must be a single line** (truncated at the first LF).

2. **Prune already-fixed entries** (separate commit; skip if none): bug-sweep-residue § Phase 4 apply-op recipes.

3. **Append blocked items** via `coordinator-queue-append --schema bug-backlog` (`--body-file`).
   Update `state/bug-backlog/.meta.yaml` (`last_sweep_commit:`/`last_sweep_at:`, zero counts too), then
   the same apply op scoped to `state/bug-backlog/`.

4. **Report to PM, by exception.** Print `## Bug Sweep Complete`, `**Found:** [total] findings
   ([X] fixed, [Y] blocked, [Z] false positives)`, `**Fixes applied:** [N] fixed — [one-line
   characterization]`, then only a tripped line (`**Tests run:**`, `**Zero-diff fixes:**`,
   `**Phase 1.5 verification:**`, `**Blocked items:**`, `**Docs verification (Phase 3.5):**`,
   `**Track C API sweep:**`). Never print `Scope`, `Patterns applied`, `Backlog pruned`, or clean items.

5. **Commit the record directory** `state/bug-sweep/{run-id}/` with the sweep's commit; a handoff
   cites it, never scratch. Patterns: `pipelines/bug-sweep/pattern-library.md`.
