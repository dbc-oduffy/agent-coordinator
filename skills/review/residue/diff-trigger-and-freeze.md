---
segment_id: diff-trigger-and-freeze
surface: diff
class: protected
order: 10
---

**Trigger — `--surface diff`:** EM has a code change ready for review (outgoing): mid-session diff before commit, completed task before next dispatch, branch ready for `/merging-to-main`, PR landing inline. OR a code-review's findings have landed and need processing (incoming).

**Freeze the diff before dispatching `code-reviewer` — part of the dispatch contract.** `code-reviewer`'s Bash is allowlist-confined to a single literal absolute `<settings-home>/bin/coordinator-doc-new --type review-findings` command (the dispatching EM resolves the settings home per `${CLAUDE_PLUGIN_ROOT}/snippets/resolve-coordinator-bin.md` and injects the literal path; engine guard `coordinator_core.bash_guards.block_reviewer_bash_outside_allowlist`, fail-closed). It cannot run `git show`/`git diff`/`git log`; without a frozen diff it reads current on-disk state, not the change under review.

- Freeze via the engine's `freeze-review-diff` through the settings-home forwarder, never a hand-typed `git diff > file` and never a hand-rolled engine-root ladder:

  `& "$env:COORDINATOR_SETTINGS_HOME\bin\freeze-review-diff.exe" --range "<scope-appropriate-range>" --slice-id "<slice-id>"`
  (shape per `${CLAUDE_PLUGIN_ROOT}/snippets/resolve-coordinator-bin.md`; PowerShell shown)

  It writes `state/review-trail/diffs/<slice-id>.diff` and `<slice-id>.head.sha` and prints the `.diff` path: capture it as `$DIFF_PATH`; non-zero exit fails loud, never dispatch over an unfrozen diff. `<slice-id>` is the branch slug, plan stem, or chunk id.

  **You choose the range** (`--range` is required, never defaulted):
  - Session-scoped (workstream-complete Step 2.9, `/handoff`): `--session-id`, per Step 2.9's own resolution logic.
  - Branch- or PR-scoped, no concurrent peers: `origin/main...HEAD`.
  - Plan- or chunk-scoped: that plan's/chunk's own commit range.
  - **Never default to `origin/main...HEAD` on a shared `work/*` branch with concurrent sessions**: it sweeps sibling sessions' reviewed commits into this review.
- Inject `$DIFF_PATH` into the brief as the primary artifact; the working tree is context only.
- **A `code-reviewer` dispatch without an injected diff path is incomplete.** `workstream-complete` Step 2.9 and `/handoff` route through this dispatch by reference.

Pre-flight: diff frozen, `$DIFF_PATH` injected; reviewer selected (A.2) and dispatched per Pattern A/B.
