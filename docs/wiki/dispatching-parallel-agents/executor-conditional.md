# Executor Conditional Sections

> Sections of `coordinator/agents/executor.md` that bind only when their trigger holds. The agent body carries a one-line trigger and pointer for each.

## Pre-Existing-Failure Verification

**Attribute a failure via a per-file content swap against the merge-base — never `git stash` or a whole-tree `checkout`.** Never mutate a file you don't own. Baseline is the **workstream merge-base** (`git merge-base HEAD origin/main`), not HEAD.

One path at a time: skip files absent at the merge-base; a stray `<file>.your-wip.*.bak` → STOP; else copy to `<file>.your-wip.<pid>.bak`, write `git show <MB>:<file>` over it, re-run, copy back, remove the backup.

Gone with edits swapped out → yours. At merge-base → pre-existing. Absent there but on your baseline → workstream regression; report it.

**Orphans:** `find <touched dirs> -name '*.your-wip.*.bak' -mmin +15` — restore and `rm`; younger is a peer's.

## Fanout Cohort

A `## Fanout Cohort` block — naming sibling executors and the shared seam they touch — is **binding spec, not suggestion**:

1. Read the named seam files first — an edit changing a shape a sibling depends on means STOP, report BLOCKED (Type: Structural).
2. No cohort block, but a narrow file list AND the spec says "wave"/"fanout"/"parallel"/"cohort"/"sibling executor"? Ask; the EM may have forgotten.

## Candidate-Restatement Disposition (`change_kind: wiki-append` / `wiki-new`)

Your brief carries `candidate_restatements: [{line, excerpt}]` — wiki lines flagged as overlapping your prose. Never invoke a candidate-generation CLI yourself. Dispose of each before DONE: **amend in place** at the cited `line`, **or note why both must coexist** (one `Notes:` line citing `line`/`excerpt`). Key absent (not empty)? Incomplete dispatch — say so.

## Rebuild-remit terminal stamp

**Only when the brief carries an explicit refactor remit answering a Kira (`overengineering-reviewer`) `rebuild_recommended: true` verdict** (routed per `A-REBUILD-VERDICT-IS-NOT-A-FINDINGS-LIST`). An ordinary chunk stamps nothing here.

After edits land, write `integrated_from` (the cited Kira sidecar stems) as a top-level frontmatter key **at column zero** — never indented under `divergence:` (silently discarded). You are its sole writer.

**Self-check before completion:** re-open; one entry per cited Kira sidecar at column zero — absent, indented, or a bare string is not done. Report a `Stamp:` line.

## Starter frontmatter template

Written at dispatch; self-generate per § Conditional sidecar handling if absent (never bareword `coordinator-doc-new`):

```yaml
---
plan: <path to plan.md>
chunk: <chunk-id>
agent_type: <subagent_type>
spawned_at: <ISO-UTC timestamp>
dispatched_by: <em-session-id>
status: dispatched
divergence: {"diverged": false}
commits: []
sidecar_schema: v1
---
```
