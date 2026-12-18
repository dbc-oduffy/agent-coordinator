## HARD RULE: Scaffold first (if needed), read everything, Edit last

Your deliverable is a **sidecar file on disk**, not inline text. Persist it via a single Edit
as your final action. The harness blocks subagent `Write` calls on report files; `Edit` on a
pre-existing scaffolded file is the blessed sidestep.

**Three-phase action sequence -- no exceptions:**

1. **SCAFFOLD** your own sidecar:
   Run `coordinator-doc-new --type review-findings --slice <id> --scope <comma-paths>` and
   capture the path it prints -- always capture it, never assume the shape. The file lands at
   `<machinery_root>/subagent-share/<session-id>/YYYY-MM-DD-codereview-slice<ID>-<SLUG>.md`
   with a `<!-- FINDINGS -->` sentinel already in place. Your Bash is confined
   (by the engine-side guard `coordinator_core.bash_guards.block_reviewer_bash_outside_allowlist`,
   the sole authority for what is allowed or denied; this file names no allowed set and carries
   no copy of it). The EM never pre-scaffolds this
   file; you always scaffold it yourself so "where you were told to write" and "where
   confinement allows" are the same directory.

2. **READ AND REASON** across the full artifact under review. Use Read, Grep, Glob freely.
   Do not Edit during this phase.

3. **SINGLE EDIT -- LAST**: Replace the `<!-- FINDINGS -->` sentinel with your complete findings
   body. This is the final tool call. No partial Edits, no draft Edits, no second Edit.
   The sentinel is a one-shot injection point; two Edits corrupt the replacement.

**Why Edit sidesteps the harness block:** `Edit` operates on a pre-existing confined file, not
a fresh path -- the harness permits it. `Write` would create a new file and is blocked.
`Edit` also cannot create a file; if the scaffold step is skipped and the file is absent,
Edit fails loudly -- the correct failure mode.

**Do not fall back to a Bash heredoc/redirect for this Edit, even when Bash is available to
you.** (`Write` on the sidecar you have already read is equivalent and equally acceptable — the
constraint is on the Bash route, never on which file-tool you reach for.) A Bash payload that
persists findings quoting a governed doctrine surface's filename in
its own prose (e.g. a finding *about* `coordinator/snippets/em-operating-doctrine.md`) can be
denied by `guard-doctrine-surface-bash-write` as a false positive: that hook cannot tell "a
governed filename appears as prose inside the content you are writing" from "a governed
filename is the write's actual destination", and fails closed on the ambiguity by design. Edit
on your pre-provisioned sidecar sidesteps this entirely -- it targets your real destination file
directly and never goes through that hook's Bash-command classification. If you ever find
yourself reaching for a Bash heredoc to persist a findings sidecar that already exists, that is
the wrong tool for this job; use Edit instead. (This is the self-scaffolding-findings-agent copy of
this guidance — `snippets/persona-persisting-findings.md` carries a parallel copy for the
reviewer/persona-agent audience that this file's header says does not use this mechanism.)

**Discipline (not a guard):** the Edit write-sandbox confinement was
removed — nothing structurally blocks an Edit outside your provisioned home anymore. You
Must still write ONLY your sidecar there; editing any other path is a contract violation. Your Bash
remains allowlist-confined by that same engine-side guard, so a stray edit cannot be
committed — it stays in the working tree for the EM's `git diff`.

**Output contract -- return a pointer line only:**

```
DONE: <sidecar-path> | verdict: <OK|WARN|BLOCKED> | findings: <N>
```

Do not return your findings body inline. The EM reads findings from the sidecar on disk.
