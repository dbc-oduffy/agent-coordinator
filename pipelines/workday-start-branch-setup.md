# Workday-Start Branch Setup

## Step 0 — Branch Setup (full procedure)

The goal is to ensure the active workstream branch reconciles with `origin/main` daily — not to create a new branch every day. The active workstream may be either:

- **Canonical** — `work/{machine}/{date-or-span}` (e.g. `work/machine-a/2026-05-06to07`). Span form is the normal shape when work runs across midnight.
- **Named long-lived workstream** — `migration/...`, `release/...`, `feature/...`, etc., authorized at create-time via the inline `COORDINATOR_OVERRIDE_BRANCH=1`. Once it exists with commits ahead of main, workday-start treats it as a legitimate workstream bus.

The hook polices branch *shape* at create-time, not branch *date* at workday-start. Daily ritual is **reconcile with origin/main**, applicable to both branch types. One active workstream branch per contributor per machine, kept current with main, until it's ready to merge. The branch is a shared bus for the concurrent EM sessions of that one contributor; `{machine}` in `work/{machine}/...` was a proxy for the operator and no longer is. The one-contributor-per-bus invariant holds only if `contributor_slug` values are guaranteed distinct, which nothing enforces today. Collision detection is the mcollab-06 branch-collision mechanism, unshipped; once it ships, a foreign contributor slug on your bus under N>=2 contributors would be an anomaly worth surfacing. `contributor_slug` is a branch-naming and shard token, not the human-identity axis.

**Implementation note:** the procedure below is the conceptual model; the live entrypoint is
the engine repo's `coordinator/bin/workday-start-step0.py`, which imports `cs_compute_machine`/`cs_parse_branch_span`/etc.
natively from `coordinator_core.machine_resolver` / `coordinator_core.daily_branch`
(de-bash campaign, unit "daily-branch" — `coordinator-daily-branch.sh` is retired).

### Step 0.1 — Sync main

Run `sync-main.py` first; abort if it exits non-zero. Never create or rename branches from stale main.

### Step 0.2 — Determine machine and today's date

```text
MACHINE=$(python3 -c 'from coordinator_core.machine_resolver import compute_machine; print(compute_machine())')   # always lowercase (the Staff Engineer F11; lib Phase 1)
TODAY=$(date +%Y-%m-%d)
CURRENT=$(git branch --show-current)
```

`MACHINE` is used in every branch name constructed below. Because `cs_compute_machine` lowercases its output unconditionally, new branches are always `work/<machine>/...` regardless of `$COMPUTERNAME` case.

### Step 0.3 — Precedence switch (evaluate in order; stop at first match)

**Check 1 — Stale-commit guard (runs first):**
```text
LAST_EPOCH=$(git log -1 --format="%ct" 2>/dev/null || echo 0)
NOW_EPOCH=$(date +%s)
AGE_DAYS=$(( (NOW_EPOCH - LAST_EPOCH) / 86400 ))
```
If `$AGE_DAYS > 2` AND `$CURRENT` matches `work/*/...` → jump to **Step 0.5 (consolidation)** using `$CURRENT` as the base. Do NOT rename; surface to PM via the A/B/C Branch Reconciliation Decision (see `commands/workday-start.md` § Step 0 conflict handling). Rationale: a stale span branch whose end-suffix happens to equal today is still dead work warranting triage, not a silent continue.

**Check 2 — Already-in-span (runs second):**
```text
LAST_EPOCH=$(git log -1 --format="%ct" 2>/dev/null || echo 0)
cs_should_prompt_rename "$CURRENT" "$TODAY" "$LAST_EPOCH"
SHOULD_PROMPT=$?
```
If `$SHOULD_PROMPT` is **1** and the branch is a valid `work/{machine}/...` form → exit Step 0 silently. Today is already within the branch's span. Proceed to Step 1.

**Check 3 — On main / detached / empty branch (runs third):**
If `$CURRENT == "main"` OR HEAD is detached OR `$CURRENT` is non-main with zero commits ahead of `origin/main` → create a fresh canonical workstream branch: check it out as `work/${MACHINE}/${TODAY}` under the inline `COORDINATOR_OVERRIDE_BRANCH=1` override (see Step 0.4's Override rationale for why the override is needed), then push it upstream with `git push -u origin`. Name collision with an already-merged branch: append `-2`. Then proceed to **Step 0.4.5 (reconcile)** and **Step 0.5 (consolidation)**.

This ceremony path passes `caller="ceremony"` and keeps the wider admission set above (main / detached / zero-ahead-non-span), the `-N` collision suffix loop, and the synchronous `push -u` — an EM is present and there is no shared boot budget to protect.

**The cut is serialized and is no longer this step's exclusive property.** `session_ensure_branch` consults the engine's liveness oracle with an explicit operation kind: a content-neutral fresh cut at HEAD **while on `main`** is permitted under live peers; checkout of a different commit and rename-with-remote-delete still refuse, and an `unknown` verdict still refuses. Exactly one session performs the cut — it is held under a tree-keyed lock — and concurrent sessions **inherit** the winner's branch rather than cutting their own. Four outcomes reach callers and each needs its own arm: `FRESH-CUT`, `ADOPTED-EXISTING` (today's branch already existed and HEAD was already at its tip), `INHERITED` (another session won the lock; the invariant holds), and `REFUSED-LIVE-PEERS`.

**A session that never runs this ceremony still gets the branch.** The same invariant is asserted at session boot by `day-branch-assert.py` (`startup` only), covering `/pickup`, `/clear` and a bare boot — none of which run Step 0 at all. That boot path is narrower than this one: `main` only, no `-N` suffix loop (it adopts today's existing branch instead), and no synchronous network push. The boot assert, not this ceremony, is therefore the owner of the invariant — it is the only surface that fires on every entry path. A machine on which no session boots at all cuts nothing, which is acceptable: a machine with no sessions produces no commits to protect.

**Why "empty branch" qualifies for fresh-cut:** a non-main branch with zero commits ahead is structurally indistinguishable from `main` for workstream purposes — it's an empty container, not work-in-progress. Cutting fresh from main is fine; nothing is being abandoned.

**Check 3.5 — Named long-lived workstream (runs between 3 and 4):**
If `$CURRENT` is non-main, `cs_parse_branch_span "$CURRENT"` returns non-zero (not `work/{machine}/...`), AND `git rev-list --count origin/main..HEAD` > 0 → this is an active named workstream bus (e.g. `migration/from-example-game-repo-...`, `release/v2.0`). Skip the rename procedure (which is `work/{machine}/...`-specific). Proceed directly to **Step 0.4.5 (reconcile)**, then **Step 0.5 (consolidation)** with this branch as base.

**Why not force a fresh daily here:** creating `work/{machine}/{today}` off main and abandoning the named workstream branch would strand potentially weeks of work on an inactive ref. The PM authorized this branch at create-time via the inline override; daily reconciliation keeps it current with main without forking.

**Consolidation scope for named workstreams:** Step 0.5 (merge open `work/{machine}/...` siblings into the active branch) is **skipped** when the active branch is a named long-lived workstream. The named bus is deliberately scoped (e.g. a migration, a release); folding generic daily work into it cross-pollutes the workstream history. Sibling `work/{machine}/...` branches stay where they are until their own session consolidates them, or until they're explicitly merged via `/consolidate-git`.

**Check 4 — Midnight-rename (runs last):**
Condition: `cs_should_prompt_rename "$CURRENT" "$TODAY" "$LAST_EPOCH"` returns 0. This means the current branch is a valid `work/{machine}/...` branch with recent commits that does not yet cover today.

**Rename target depends on `COMMITS_AHEAD` (origin/main..HEAD):**
- **`COMMITS_AHEAD > 0`** — genuine unmerged work crossing the day boundary → span suffix `work/{machine}/{start}to{today-DD}` (e.g. `work/machine-a/2026-06-01to02`). The span is honest: it advertises real multi-day WIP.
- **`COMMITS_AHEAD == 0`** — the branch's historical work has all merged to origin/main (or main has moved ahead and we are strictly behind). A span name here would be **misleading**: it claims multi-day WIP that no longer exists. Rename to **today-only** `work/{machine}/{today}` instead; the reconcile leg (Step 0.4.5) then fast-forwards onto origin/main. Doctrine 2026-06-02 — this is *reconciliation with an honest name*, not rotation: 0-ahead means there is no ongoing work to abandon, so "reconcile not rotate" is satisfied, not violated.

Run the rename procedure below silently (no prompt — engineering housekeeping, not a product call). Emit a one-line notice in the Morning Briefing:
```
Renamed $OLD → $NEW (crossed midnight)
```
PM can revert via `git branch -m` if they object.

### Step 0.4 — Rename procedure (the Staff Engineer F5 — atomic, reversible)

`START_DATE` comes from `cs_parse_branch_span` on the old branch name. `NEW` is computed by the same 0-ahead vs >0-ahead rule as Check 4 above: 0-ahead names today-only (`work/${MACHINE}/${TODAY}`); >0-ahead names the span suffix via `cs_format_span_suffix` on `START_DATE`/`TODAY`.

**Concurrent-rename race guard (plan Risk #3):** another session on this machine may have already renamed while this one prompted. Re-read the current branch name first; if it already ends in today's day-of-month suffix, another session won the race — report "Branch already renamed by another session — nothing to do," keep that branch as the active one, and skip straight to Step 0.5.

Otherwise the rename runs in two steps, both under the inline `COORDINATOR_OVERRIDE_BRANCH=1` override (see Override rationale below): first a cheap, reversible local rename (`git branch -m`), then an atomic remote rename via `git push --atomic`, which sends the new-ref-create and old-ref-delete refspecs in one transport round-trip so both succeed or both fail (requires git ≥2.4, GA since 2015). If the atomic push is rejected, roll back the local rename so local and remote stay consistent, then surface a clear error ("remote rename rejected; local rolled back … check remote ref-update hooks or push permissions") rather than leaving the two out of sync. On success, set the new branch's upstream tracking to `origin/${NEW}`; a failure here is surfaced as a visible warning, never silently swallowed, since the atomic push already published the ref and an unexpected `--set-upstream-to` failure is worth a human's attention.

**Override rationale:** `git branch -m` and `git push --atomic` are both hook-blocked ops when the target name is being mutated. The inline `COORDINATOR_OVERRIDE_BRANCH=1` is required on each of the three git commands (rename, push, rollback). Never export this variable — set it inline per command.

### Step 0.4.5 — Reconcile with origin/main (daily ritual)

Applies to any non-main active branch — canonical `work/{machine}/...` or named long-lived workstream. Runs after the precedence switch resolves and after any rename, before consolidation.

Fetch `origin/main` first. If the active branch already has `origin/main` as an ancestor, there is nothing to do. Otherwise attempt a fast-forward merge (`git merge --ff-only origin/main`, under the inline `COORDINATOR_OVERRIDE_BRANCH=1` override — see Override rationale below) and report the fast-forward. If the fast-forward isn't possible, fall back to an explicit `git merge --no-ff origin/main` (same override, with a `reconcile origin/main into <branch> (workday-start)` commit message) and report the merge. If that merge also fails, abort it (`git merge --abort`), report the conflict for the A/B/C Branch Reconciliation Decision, and stop — do not proceed to Step 0.5 until the PM resolves it.

**Why this replaces "cut a fresh daily off main":** other contributors push to `origin/main` independently. The active workstream branch needs that work folded in daily to stay mergeable — abandoning the branch and cutting a fresh one off main would lose the in-progress workstream. Conflicts on reconcile use the same A/B/C decision flow as consolidation conflicts (`commands/workday-start.md` § Step 0 conflict handling).

**Override rationale:** `git merge origin/main` does not mutate a branch ref, but the hook surface includes `git merge` in some shells (compound parsing). Inline override is cheap insurance; remove if hook coverage analysis confirms it's not needed.

### Step 0.5 — Consolidate open branches

**Superseded — conceptual model of retired auto-consolidation, not a live step.** This is the
pre-2026 auto-merge-siblings design the "conceptual model" note above describes; it was never
ported to `workday-start-step0.py`. Today's `/workday-start` does NOT auto-merge sibling
`work/{machine}/...` branches inline — consolidation is PM-invoked via `/consolidate-git` (see
`commands/workday-start.md` § Step 0 conflict handling, option A), and passive orphan detection
runs via `commands/workday-start.md` § Step 0.5 (Orphan Branch Sweep, a different mechanism: a
read-only `orphan-branch-sweep` scan, not a merge). The blocks below document the retired design
for historical rationale only — do not execute them.

Find open (unmerged) work branches for this machine by listing `work/*` branches not merged to main and filtering to this machine's prefix, case-folded (the legacy uppercase transition period is over but mixed-case strays still appear from manual branch creates).

Exclude the current active branch from the result list. For each remaining branch:
```text
COORDINATOR_OVERRIDE_BRANCH=1 \
COORDINATOR_OVERRIDE_BRANCH_REASON="workday-start step 0 consolidate {branch-name}" \
git merge {branch-name} --no-ff -m "consolidate {branch-name} into active workstream branch"
```

- **Clean merge:** continue to next branch.
- **Conflict:** `git merge --abort` immediately. Report: _"Merge conflict consolidating {branch-name} — manual resolution required."_ Do not attempt automatic resolution. Surface to PM via the A/B/C Branch Reconciliation Decision.
- After all merges: old branches remain as refs (do not delete — PM may want to inspect).

### Step 0.6 — Push and report

**Superseded — conceptual model of a retired explicit push step, not a live step.** Like Step 0.5
above, this predates the per-commit auto-push hook (`coordinator-auto-push`, → global
`~/.claude/CLAUDE.md` § Git extras) that now covers `work/*`/`feature/*` crash-insurance pushing
on every commit; the current `commands/workday-start.md` numbering repurposes "Step 0.6" for the
unrelated Agent Worktree Sweep. Documented here for historical rationale only — do not execute.

The retired step located the engine authoring checkout (checking `REPO_AGENT_KLABAUTER`, then `AGENT_KLABAUTER_ROOT`), failing loud with remediation guidance if none resolved, and pushed the active branch computed via that root's `coordinator-current-branch.py`.

Report:
- _"On branch {active-branch}. Consolidated N open branches: {list}."_
- _"On branch {active-branch}. No open work branches to consolidate."_
- _"Renamed {old} → {new} to reflect midnight span."_ (if rename occurred)
- Conflicts blocked consolidation: flag clearly.

**Why this matters:** without consolidation, sessions pile up unmerged work branches indefinitely. The span-aware rename keeps the active branch name accurate without splitting the workstream history across a date boundary.
