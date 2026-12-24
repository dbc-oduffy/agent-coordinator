---
name: workstream-start
engine-role: engine-ask
description: Orient session — preflight, load context, choose work
allowed-tools: ["Read", "Grep", "Glob", "Bash"]
argument-hint: "[task-description]"
---

# Workstream Start — Preflight and Orientation

**Non-Claude EM:** for session orientation use the
`coordinator/docs/wiki/non-claude-workers/non-claude-em-path.md` engine ops.

For a supplied ask, apply [Work selection](#work-selection) before preflight or orientation.

---

## Setup-freshness probe

If `state/.repo-setup-just-ran` exists, delete it, print `Setup just ran: running orientation once now.` and continue with Orient; the sentinel never suppresses orientation.

<!-- engine-gap: field=session.setup_just_ran producer=unknown memo=engine-gap-markers-name-a-memo-that-was-never-filed.md -->

**Machine profile.** Consumer box: `machine-local get coordinator.machine_profile` is
`consumer`. Skip author-only steps there silently.

## Orient

The session-cadence orient spine (health, staleness, handoff triage, branch checks, ...) is
computed. PowerShell (Shape W, `${CLAUDE_PLUGIN_ROOT}/snippets/resolve-coordinator-bin.md`):
`& "$env:COORDINATOR_SETTINGS_HOME\bin\orient-assemble.exe" brief --cadence session`. Read the
JSON. Every `directives[]` entry names a CLI to run when not `already_satisfied`; on a consumer
box skip any that reads fleet state (group-EM watch, cross-repo memo inbox, fleet registries,
Cockpit). Every `judgment_points[]` entry is an open branch: resolve it yourself — present each
with its `dispositions[]`, pick, drop none. Don't hand-run what these compute.

**Do NOT load, summarize, or act on any handoff the orient output surfaces** — a `ready-to-fire`
directive naming one is not implicit selection. When the PM asks for one, read the full file and
set `HANDOFF_LOADED=true` for Engage (or the PM uses `/pickup`). A markdown in `state/handoffs/YYYY-MM/`,
`tasks/`, or `archive/` may already be addressed by later commits: verify.
<!-- engine-gap: field=handoffs.stale_advisory_reconcile producer=unknown memo=engine-gap-markers-name-a-memo-that-was-never-filed.md -->

**Route-to-baton default:** a memo/finding/triage item inside an active handoff's scope
(`state/handoffs/YYYY-MM/*.md`, `status: open|claimed`) gets a dated `## Routed from inbox triage
(<YYYY-MM-DD>)` note, committed with pathspec, then `archive-stamp-cli resolve-memo <memo>
--decision accepted` with the baton as decision-note, `--realized-by` and `--in-repo-capture` (memo stays open if the capture didn't land). **`tasks/`/`archive/` gitignored?** Warn — must track.

### Session residue not covered above

Bin paths are relative to settings-home `bin/` (`${CLAUDE_PLUGIN_ROOT}/snippets/resolve-coordinator-bin.md`). **One shell call** for these three non-gating probes:

- **Safety commit**, non-negotiable, don't ask, no-op if nothing to commit:
  `coordinator-safe-commit --blanket --invoking-command workstream-start "chore:
  workstream-start sweep — pre-orientation capture"`.
- **Setup-state self-heal**, silent: `coordinator-setup-state auto-record-if-source-is-live`.
- **Outbox drafts:** `coordinator_core/workday_start/outbox_drafts.py` — non-empty → surface verbatim.
- **Open-baton prune and index:** `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/baton_open_set.py" prune`, then `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/baton_open_set.py" index`; surface stale candidates (`AN-OPEN-BATON-SET-IS-PRUNED-BY-A-CEREMONY-NOT-REMEMBERED`).

**Branch detection** is its own call and gates everything after; main is read-only. Stay on
a non-main branch (including `coordinator.dayBranch`). On main, run `sync-main --quiet`
(report divergence first), then — author box only — create `work/{machine}/{date}` (`-2` on
collision), unless the branch-day-span directive supersedes. A consumer box stays on the branch and cuts nothing.
Diverged from `main` >2 days → recommend `/merging-to-main`, wait for the PM.

### Context load — not part of the shared spine

- **Lessons.** Count `state/lessons/*.yaml` (`query-records --type lesson`); read `CONTEXT.md` if present.
- **Action items / roadmap.** Skip if `state/.workday-start-marker` has today's date; else read the first of `ACTION-ITEMS.md`, `ROADMAP.md` (or `docs/` variants) and give an active/blocked/ready summary for the Engage menu.
- **Orientation check.** SessionStart already injected orientation — don't re-read it. No fresh cache → point at `/workday-start` or `/update-docs`. Review-trail: surface the last basename of `state/review-trail/**/*.json` and `archive/review-trail/**/*.json`.
- **Doc index.** `docs/README.md` present → note wiki/research/plan counts.
- **Author box only.** `project-rag` MCP → report `project_subsystem_profile()` count; prefer `project_subsystem_profile("<name>")` over Explore.
- **Record corpus.** At workstream start, consult the repo's plans, handoffs, decisions and wikis: `coordinator/docs/wiki/planning/record-corpus-consultation.md`.

---

## Engage

### Work selection

**Handoff loaded?** If `HANDOFF_LOADED=true`: **the handoff IS the work order.** No
menu, no "what should this agent work on?", no "want me to proceed?" Read any referenced files
not yet in context, then **route the first action item** per pickup (`skills/pickup/SKILL.md`). Multiple next steps → execute in order
unless the PM redirects.

**Fresh work, including confident XS, sizing-only or research-only?** Do it yourself only if it is quick and you are sure of it, otherwise submit it through engine-ask ([When the PM addresses you as EM](../../templates/unimatrix/peer-doctrine.md#when-the-pm-addresses-you-as-em)).

> **Do not ask whether to dispatch** — invoking this skill IS the request; it dissolves no gate this skill's own body names.

**Fresh-install branch — ONLY when no handoff is loaded AND `$HOME/.claude/.coordinator-fresh-install` exists.** Delete the sentinel BEFORE emitting: `~/.claude` is the live install, the onboarding handoff if present, first steps (co-write `CLAUDE.md`, `/repo-setup`, `/workday-start` daily).

**Otherwise, the standard work menu** — apply Work selection to the chosen item before loading its context:

1. **Implementing** — read the routed plan. 2. **Fixing a bug** — identify the symptom. 3. **Reviewing** — identify the target. 4. **Research** — state the question. 5. **Maintenance** — health check, weekly audit, or debt triage.
5a. **Strategy/ceremonies** — `/shape`, `/goal-setting`, `/roadmap-planning`, `/spike` (PM-gated,
    never EM/subagent-initiated: `spike/SKILL.md` § Invoke Gating)
6. **Work the backlog** — surface depth of central (`coordinator-state-root.py --central`) and
   local `state/improvement-queue/*.yaml`; `state/bug-backlog/*.yaml` ≥10 open P1/P2, or any
   `status: open` in `state/cross-repo-commitments/`, → advocate `/bug-blitz`.

   **Red-suite predicate — independent of backlog depth.** Read `state/test-red/<machine-local get
   coordinator.machine_slug>.yaml` if present (absent/malformed → skip). Per tier, delta against
   `acknowledged.baseline` (live) else `previous.failing`; advocate `/bug-blitz` — **naming the tier
   and delta counts, never a bare "the suite is red"** — when `new` is non-empty, the acknowledgement
   is null/void/expired or its owner closed while `failing[]` is non-empty, or `failing` is `null`
   (never clean). An acknowledged, unexpired, all-`persistent` set advocates nothing. Reads the record only.
   <!-- engine-gap: field=test_red.advisory producer=unknown memo=engine-gap-markers-name-a-memo-that-was-never-filed.md -->
7. **Other** — ask the user to describe it; load relevant context.

`$ARGUMENTS` provided → apply Work selection and skip the menu. Otherwise offer the tracker's ready/executing items and plan docs.

### Status report

Two lines: repo state (uncommitted changes may be a peer's), current branch.
<!-- engine-gap: field=session.repo_status_summary producer=unknown memo=engine-gap-markers-name-a-memo-that-was-never-filed.md -->
