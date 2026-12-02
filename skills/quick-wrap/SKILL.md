---
name: quick-wrap
description: "Short session close: commit, loose ends. Not workstream-complete."
version: 1.0.0
allowed-tools: ["Read", "Edit", "Bash", "Grep", "Glob", "Skill"]
argument-hint: "[optional context]"
---

# Quick Wrap — the Light End-of-Work Close

**Non-Claude EM:** a non-Claude EM takes the engine-op path at
`coordinator/docs/wiki/non-claude-workers/non-claude-em-path.md`.

An `emit-dispatch-workflow` run closes in-run. For a finished, small, unremarkable session; fail an entry condition: take the named remedy.

---

## Entry test — ALL four must hold

| # | Condition | Read | If it fails |
|---|---|---|---|
| 1 | **No governing plan** drove this session's work † | `close_gate.governing_plan` — `quick-wrap-assemble brief` | `/workstream-complete` |
| 2 | **Diff under the review brightline** — <500 novel LOC, <5 commits, <4 surfaces | `close_gate.diff` — `quick-wrap-assemble brief` | **Scoped review, then wrap** (below) |
| 3 | **What this session claimed is finished here** ‡ | `artifact.chain.ancestor_count` — `pickup-assemble brief <path>`; nothing claimed passes | `/handoff`, if the claimed baton is not finished |
| 4 | **Work is finished** — nothing in-flight for a successor | judgment | `/handoff`, only if context pressure genuinely forces the stop |

**† `spec-dispatch`.** `close_gate.governing_plan.scope_mode == "spec-dispatch"` passes test 1 as a
deferred obligation: step 2's reconciliation micro-step runs and step 5 reports it. `dispatch`-routed
sessions carry `governing_plan.present: false` and pass.

**‡ A claimed baton closes here, with or without ancestors** (step 2). Report gross and novel counts in step 5 when the `close_gate.diff` carve-out drops it under the line.

### The named routes past test 2

Test 2 failing means a review is owed. Route 1 is the default.

**1. Scoped review, then wrap.** Register the reviewed file list with
`review-findings-ledger targets --add`, dispatch a reviewer scoped to the risk surface
(`Skill(coordinator:review-code)` diff-shaped, or `coordinator:code-reviewer`); it verifies its own ledger; run the checklist, verdict in step 5.

> **Do not ask whether to dispatch** — invoking this skill IS the request; it dissolves no gate this skill's body names.

**2. Successor-runs-review handoff — only when the owed review is genuinely un-runnable in this
session.** Per `coordinator/skills/handoff/SKILL.md` § Step 0 trigger 4; terminates in `/handoff`, never in `/execute-plan`'s Phase-5 halt.

Tests 1, 3, 4 route to their sibling. **A lesson is not a disqualifier** — capture via the `lesson` CLI, then wrap.

- **Branch ready to ship** → `/merging-to-main` (quick-wrap ends a session, never a branch).
- **End of the working day** → `/workday-complete`, never both.

**Mutual exclusion.** `/quick-wrap`, `/workstream-complete`, `/handoff`: one closing ceremony per session; two workstreams close separately, named which.

---

## The checklist

Five steps; longer than a few minutes = the entry test was wrong.

**1. Commit.** The safe-commit op computes this session's safe pathspec and commits; publishing is the separate cadence checkpoint:

<!-- VERBATIM -->
PowerShell: `& "$env:COORDINATOR_SETTINGS_HOME\bin\coordinator-invoke.exe" session.safe_commit_offer '{"cwd":"<repo-root>","session_id":"<this session's id>"}'`
(Shape W, `${CLAUDE_PLUGIN_ROOT}/snippets/resolve-coordinator-bin.md` § The door); POSIX: the bare `coordinator-invoke` door.

**Pass `session_id` explicitly — the op refuses without it.** Payload is one positional JSON
string, not `k=v`. **Never pass `--repo`.** `"dry_run": true` previews.

**Do not ask whether to commit.** Run it; report what `rendered` says landed. `"message": "<subject>"` for one group, `groups` (`{"paths": [...], "message": "..."}` list) for several.

**Residue gate.** `"$_py" "${CLAUDE_PLUGIN_ROOT}/bin/close-residue-check.py" --session-id <this session's id>` before the commit only reads `groups`; after it gates (exit 1 refuses the close: commit or ignore the listed residue).

**2. Close loose ends.** The judgment step — sweep what this session actually touched:

- A **queue entry** resolved this session: `git mv state/<queue>/<slug>.yaml archive/<queue>/<YYYY-MM>/<slug>.yaml`, set
  `status: closed`, `closed_at:`, `closed_by:`. An actioned **inbound cross-repo memo** → resolve it.
- **An unclosed residual** in prose only: file it, one `coordinator-queue-append --schema bug-backlog`
  call each. Naming it in step 5 alone is dumping it.
- A `scope_mode: spec-dispatch` plan authored/executed this session: tick ACs, set `plan-tasks`
  dispositions; a met terminal judge stamps `status: implemented`
  ([terminal-judge](../../docs/wiki/reviewer-pipeline/terminal-judge.md)); verify, never restamp; else `d-stamp-plan-implemented` owns it
  (`A-PLAN-SELF-COMPLETES-ONLY-ON-A-MET-TERMINAL-JUDGE`).
- A plan this session executed whose `exit_criterion_met` is absent blocks the close;
  `asserted: false` routes to `/handoff` or a Phase-5 halt.
- **The baton this session claimed and finished.** With ancestors, first append the Session
  Ledger row (`coordinator-invoke handoff.append_session_ledger`). Then stamp
  `deployment_state: shipped` + `shipped_in: <this session's commit>` (both keys); `status` stays `claimed`.
- **A `dispatch`-routed sizing that routed this session:** the close stamps it `shipped` (never one with `requirement_register`) when
  this session committed the sizing file and non-bookkeeping work; else stamp by hand
  (`j-dispatch-sizing-ship-failed`). A second unfinished XS: `status: declined` first.
- **Each sizing this session made terminal** (`close_gate.terminal_sizings`): `coordinator-invoke fleet.archive_terminal_sizings
  '{"mode":"already-terminal","dry_run":false,"candidate_ids":["state/sizings/<slug>.yaml"]}'`
  (commits itself; a hand `git mv` is refused); never others' sizings.
- `coordinator-fold-execution-record` sidecars: settle a diverged one
  (`j-diverged-sidecars`/`-degraded`), then delete; never open.

**Before the drain:** `coordinator-complete-entry` (title, ≤8 sentences, nature), once per session; capture lessons (`lesson` CLI).

**Then drain — MANDATORY, the last act of this step:** run `sweep-terminal-handoffs`
(`"${COORDINATOR_SETTINGS_HOME:-$HOME/.coordinator-claude-settings}/bin/sweep-terminal-handoffs"`; PowerShell `& "$env:COORDINATOR_SETTINGS_HOME\bin\sweep-terminal-handoffs.exe"`) once,
after every stamp above. **Check the close condition: `state/handoffs/` holds no
record carrying a terminal `deployment_state` when you report.** Live batons sit only at `state/handoffs/YYYY-MM/<file>.md`; the sweep files terminal ones at `archive/handoffs/YYYY-MM/<file>.md`.
`[[terminal-batons-are-swept-at-close-not-left-to-the-next-ceremony]]`

**3. Refresh.** `regenerate-orientation-cache --invoker quick-wrap`.

**4. Changelog.** `& "$env:COORDINATOR_SETTINGS_HOME\bin\workday-complete-step9-append-changelog.exe" --no-push` (POSIX `$COORDINATOR_SETTINGS_HOME/bin/workday-complete-step9-append-changelog --no-push`). Rerun-safe.

**5. Report.** Four lines: what landed (commit SHA), the completion entry path, what you closed,
what's deliberately open. Six for `scope_mode: spec-dispatch`: add the `code-reviewer` verdict + ledger verified + one
commit, and that plan-reconciliation ran. Stop.

---

## Anti-scope

- **Never deletes, force-pushes, or rewrites history** (no `reset --hard`, `checkout --` over
  another's hunk, branch deletion, rebase); authorized: a scoped forward commit, a `git mv` into archive,
  the terminal-status write on this session's own sizing or baton.
- **Writes no handoff or spinoff**; lessons only through the `lesson` CLI.
- **Runs no test suite**; a suite known red fails the entry test. **Opens no review trail**; never closes a queue entry it didn't resolve.
- **Closes a *session*, never a *workstream*** — never emits a "Session Complete" header.