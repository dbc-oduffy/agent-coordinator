---
segment_id: plan-triage-and-exit
surface: plan
class: protected
order: 7
---

**Plan-surface additions to Branch B's classification rows.**

- **Artifact-shape tradeoff.** On a **refactor-over-patch** signal, surface a refactor proposal; *"too big"* means genuinely complex, not merely large (`${CLAUDE_PLUGIN_ROOT}/snippets/em-operating-doctrine.md` § How to Decide).
- **Worker dispatch recommendations.** Eligible on plan reviews: `doc-link-checker`. `security-audit-worker` does NOT fire (needs runtime artifacts); surface a reviewer naming it to PM.

**Prior-art mutability and elevation.** Only a PM-authorized prior-art mutation deliverable lets the director-elevated reviewer override the prior-art-checker's `update-plan`/`update-prior-art` recommendation; the authorization phrase must appear verbatim in the dispatch brief or it escalates as ASK. Default: the plan adapts to prior art.

**Review-integration rung.** When all reviewer integration is complete, invoke (PowerShell hosts: Shape W) `& "$env:COORDINATOR_SETTINGS_HOME\bin\review-exec-auth-stamp.exe" mark-reviewed <plan-path>`: it flips `draft` → `reviewed` and writes no `execution_authorized_*` field. A non-zero exit is a real refusal to investigate.

**Review exit — proceed and report.** Report the plan reviewed and integrated and PROCEED. Exactly two stops survive: (a) the plan carries candidate scope cuts, (b) the plan's next act is irreversible and external.

**The deferral slate rides with the scope-cut stop, argued not listed:** per candidate cut, the case for, the case against, and the EM's recommendation with confidence, never an ID list. Above n=4 cuts present buckets and a spinoff proposal. Cut rows flip via `plan_tasks.mutate` only AFTER the PM rules.

**Precondition — land every plan-body edit the approval entails before closing any cut row through `plan_tasks.mutate`.** With a `grouping_approvals` frontmatter key: the approved `do` / `defer` / `ruled_out` grouping block(s) (`status: approved`, `approver`, `approved_at`, verbatim `pm_utterance`, membership `digest`) and the plan-header `Status:` line. **Never author the `digest` yourself**; take it from (Shape W, `${CLAUDE_PLUGIN_ROOT}/snippets/resolve-coordinator-bin.md`)
`& "$env:COORDINATOR_SETTINGS_HOME\bin\plan-tasks-grouping-digest.exe" --plan <plan-path> --grouping do|defer|ruled_out --cut <id>:<disposition>[,...]` — `--cut` for every row the PM's cut-set closes. No computed value: leave the grouping `pending`. (No `grouping_approvals` key: legacy per-row `pm_approved:` flips in the `yaml plan-tasks` spine.)
Then `/handoff` so a fresh session runs `/execute-plan` via `/pickup`; same-session `/execute-plan` is the token-economics carve-out only.
