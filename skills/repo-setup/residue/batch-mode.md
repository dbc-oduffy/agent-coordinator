---
segment_id: batch-mode
class: protected
order: 4
situation: batch
---
## Batch Mode (--batch)

PM runs it from `~/.claude`; driver `lib/bootstrap-orchestrate.py`. Per repo in `~/.claude/working-repos.yaml` (repos not on disk: `not-on-disk` in the summary table and skipped): single-repo phases with the `add-existing-project` lane's directives and defaults; an existing artifact is never overwritten or re-asked.

**Idempotency:** a re-run on a fully-bootstrapped fleet exits 0 with "already current" rows and zero writes. **Hook-respect:** target-repo commit hooks run (no `--no-verify`); a hook failure marks the repo failed.

| Repo | Status | Notes |
|------|--------|-------|
| `/x/some-repo` | succeeded | currency stamp updated |

Statuses: succeeded, already current, not-on-disk, failed; exit 0 unless a repo failed.
