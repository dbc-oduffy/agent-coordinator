---
title: ".gitattributes LFS Carve-Outs — Last-Match Semantics"
status: active
kind: doctrine-wiki
created: 2026-05-18
---

# .gitattributes LFS Carve-Outs — Last-Match Semantics

## Overview

`.gitattributes` patterns are matched line-by-line; the LAST line whose pattern matches a given
file determines that file's attributes. This is the opposite of the `.gitignore` mental-model
(first match wins), and it is a common foot-gun.

When LFS is in use and you want to carve out an exception ("track these `.bin` files in regular
git, even though `*.bin filter=lfs` exists earlier"), the carve-out line MUST appear AFTER the
generic rule. Placing it before the generic rule is silently wrong — the generic rule re-applies
and the carve-out has no effect.

## The Failure Mode

```gitattributes
# .gitattributes — WRONG ORDER
deploy/keep-*.bin -filter -diff -merge -text   # carve-out is BEFORE…
*.bin filter=lfs diff=lfs merge=lfs -text      # …so this line wins for keep-*.bin too
```

```gitattributes
# .gitattributes — CORRECT ORDER
*.bin filter=lfs diff=lfs merge=lfs -text
deploy/keep-*.bin -filter -diff -merge -text   # carve-out AFTER the generic rule
```

Verification: `git check-attr --all deploy/keep-foo.bin` — Git prints the resolved attributes
for that path. If `filter` is still `lfs`, the ordering is wrong.

## Silent Failure Chain (project-rag-ue-addon)

1. `.gitattributes` has `*.bin filter=lfs` with no effective carve-out (carve-out existed but
   appeared BEFORE the generic rule, so it was overridden).
2. A new `.bin` fixture is committed locally; Git generates an LFS pointer file.
3. A worktree dispatch creates `.claude/worktrees/agent-<hash>/` and attempts to smudge the LFS
   pointer so the agent can read the real file content.
4. Smudge fails — the LFS object was committed but not yet pushed; the LFS server has no object.
5. Worktree creation aborts with a cryptic LFS-smudge error.
6. Every Agent dispatch (worktree-isolated mode) fails until the root cause is diagnosed.
7. EM sees "Agent dispatch failed"; the actual cause — carve-out ordering in `.gitattributes` —
   is not visible in the error message.

The cascade is: wrong attribute ordering → LFS pointer for non-LFS file → smudge miss →
worktree abort → dispatch blocked.

## The Rule

For every `.gitattributes` entry that intends to OVERRIDE a more-general rule:

1. Confirm the more-general rule appears EARLIER in the file.
2. Place the carve-out AFTER it.
3. Verify with `git check-attr --all <path>` — Git resolves and prints the winning attribute
   for that specific path.
4. If the carve-out is for test fixtures or generated assets that will never be pushed to an
   LFS server, add it at time of first commit — not retroactively after smudge failures start.

## Onboarding Checklist Addition

At repo setup time (`/repo-setup`), if `.gitattributes` is present:

- Read the file; identify every `filter=lfs` rule.
- For each LFS rule, ask: "are there fixture paths, test-data paths, or generated-asset paths
  that are currently or likely to become tracked by this pattern but should NOT go through LFS?"
- Add any carve-outs immediately AFTER the corresponding LFS rule.
- Run `git check-attr --all <representative-path>` for at least one path per carve-out to
  confirm the resolved attribute is `-filter` (not `lfs`).

Propose adding a `gitattributes audit` step to `coordinator/skills/repo-setup/SKILL.md`.

## Quick Diagnostic

```bash
# Show resolved attributes for every tracked file — pipe through grep to find surprises
git ls-files | xargs git check-attr filter | grep lfs

# Check a single path (most useful during investigation)
git check-attr --all path/to/suspect/file.bin
```

If a path you expected to be a carve-out shows `filter: lfs`, the carve-out line is either
absent or ordered before the generic rule.

## Gitignore `!` Negations Cannot Re-Include Under an Excluded Parent

Gitignore `!` negation patterns cannot re-include a file under an excluded parent directory. If `scratch/` is gitignored, `!scratch/important.md` has no effect. Stacked negation chains that un-ignore parent directories then re-ignore children silently expose unrelated trees. `git add -f <file>` with a documented inline comment (`# tracked intentionally — <reason>`) is the correct carve-out for intentional tracked-in-scratch files. Apply: whenever needing to track a specific file inside an ignored directory, use `git add -f` + a comment rather than negation chains.

## Related

- → `docs/wiki/concurrent-em-git-operations/lfs-coordinator-auto-push-merge.md` (LFS + post-commit hook interaction)
- → `docs/wiki/dispatching-parallel-agents/agent-dispatch-economics.md` (worktree-creation costs and failure modes)
- → `coordinator/skills/repo-setup/SKILL.md` (gitattributes audit step — propose adding)

## SC-DR-018 — A Whole-Tree `git stash` Is a Destructive Op Against Every Live Peer

*Relocated from `scoped-safety-commits.md`.*

**Renumbered 2026-08-03 from , which two distinct records carried.** The identifier now
belongs solely to §  (the self-contained-oracle ruling, :976) — that one keeps the number
because it is cited across the engine-plane boundary (the engine's `schema_validate.py` backlink
comment and its guard-override-keys reference table) and in
`coordinator/docs/wiki/coordinator-tripwires/`. This record was cited by number nowhere, so it is the cheap
side to move. Nothing about either ruling changes. A pre-2026-08-03 citation of ""
resolves to the self-contained-oracle record; if it reads on stashing, it means this one.

**Rule: on a shared working tree, stash your own paths and nothing else —
`git stash push -u -- <your paths>`. The pathspec is not optional.**

`git stash` reads as a safe, reversible, private operation. On a solo tree it is. On the shared
workstream bus — which coordinator doctrine states is the *normal* case, not an edge case — a
pathspec-less stash reaches into every concurrently-running session's uncommitted work and takes
it. `-u` widens the blast radius to their untracked files too.

**It is worse than a blanket `git add`, for one reason: it is silent.** A blanket add at least
leaves a commit in `git log` that a victim session can find and attribute. A stash leaves
nothing on the branch at all. The victim sees work that its own executors reported writing,
absent from disk, with no error — and the cheapest wrong conclusion available is "the executor
hallucinated the write," which leads to re-dispatching agents over work that already exists.

### The tell

**Tracked-file modifications reverted, untracked files survived.** That combination is close to
diagnostic. A peer commit would show in `git log`; a `git checkout -- .` or `git restore .`
reverts tracked files but a plain stash does too — the discriminator is that `git stash list` has
a new entry whose parent is a commit you recognise. Check `git stash list` *before* concluding
anything was never written.

### Recovery — extract, never `pop`

A stash entry is a commit, so nothing is lost; the danger is in how you get it back.

1. **Snapshot first:** `git stash show -p 'stash@{0}' > recovery.patch`.
2. **Enumerate:** `git stash show --name-only 'stash@{0}'`. Note the entry has multiple parents —
   `^1` is the base commit, `^2` the index state, and **`^3` the untracked-files commit when `-u`
   was used**. Untracked deliverables (new scripts, new tests, new decision records) are in `^3`
   and are invisible to `git stash show`, which reports only tracked modifications. Enumerate it
   separately with `git ls-tree -r --name-only 'stash@{0}^3'`. **A clean or no-op
   `git stash apply` is not this check.** Against a HEAD that has moved past the stash's base it
   proves only that the *overlapping* files already match; content unique to the stash (a
   counter, a pinned number, a file HEAD never received) is untouched by the apply and stays
   invisible. Verify loss-or-no-loss by diffing the named paths from
   `git stash show --name-only` against the *current* tree
   (`git diff HEAD 'stash@{0}' -- <paths>`; empty means the content survived), and by
   testing each `^3` path from that `ls-tree` listing with `git cat-file -e HEAD:<path>` — never
   by the apply's exit status.
3. **Classify every file as yours or a peer's** before extracting anything. Use diff *shape*, not
   memory: a mechanical backfill hunk that adds only one known field is yours; a multi-line
   semantic edit to a baton another session holds is not. Per-file diffs come from
   `git diff 'stash@{0}^1' 'stash@{0}' -- <file>` — note that `git stash show -p <stash> -- <file>`
   does **not** accept a pathspec that way and silently returns an empty diff, which reads as
   "no changes to this file" and will mislead you.
4. **Extract only your paths** into a patch and `git apply --3way` it. Pull untracked files out of
   `^3` individually with `git show 'stash@{0}^3:<path>' > <path>`, guarding each with an
   existence check so you never clobber a file a peer recreated in the interim.
5. **Commit your recovered work immediately.** The tree that ate it once will eat it again.

**Never `git stash pop`** on a shared stash: it restores the peers' files into *your* tree, where
they will be swept into your next commit, and it consumes the entry. **Never `git stash drop`** —
the peers' work is still in there and that entry is their only recovery path. Leave the stash in
place and say so, so the affected sessions can extract their own halves the same way.

### Why the rule reads as a recommendation elsewhere

The `## Concurrent-EM Git Operations` bullet in `CLAUDE.md` framed stash as the probe-isolation
idiom without a pathspec, because probe isolation is a real and good use of it. The correction is
narrow: keep the idiom, make the pathspec mandatory. A probe only ever needs its own files.

*Provenance: a real incident during a large execution wave.
A peer stashed the whole tree mid-wave and swept six executors' output; two chunks (a schema
field-set and a 32-file frontmatter backfill plus its script, test, and decision record) were
recovered by the procedure above. Third work-destruction event on that branch that day — the
predecessor handoff records two blanket-commit incidents earlier the same day.*

## SC-DR-017 — Check 7's "no signal" premise is retired; the solo bare-commit exemption must consult Check 6's touch-list comparison

**Ruling (doctrine, doctrine plane): the guard asymmetry reported against the coordinator engine's bash-guard
dispatch checks is real, and the fix is to make the solo-bare-commit escalation (Check 7) consult
the same touch-list signal Check 6 already computes, rather than leave that shape permanently
advisory-only.**

**The premise.** Check 7's own docstring declines to escalate a solo bare `git commit` to a deny
because "no command-level signal at all" distinguishes session-own staging from a peer's for that
shape. That premise is false as stated: Check 6, ~1,200 lines earlier in the same module, already
resolves exactly this — it compares each staged path against the session's `touched.txt`, resolves
the owning session id by scanning peer touch lists, and has a deny path gated behind
`COORDINATOR_SCOPE_STRICT`. The two checks disagree about whether the signal exists, in the same
module, because they were authored at different times against different assumptions — not because
the signal is genuinely absent for the bare-commit shape. (Reported with live evidence: a
`git mv`-shaped rename absorbed into three unrelated peer commits in ~20 minutes, one session, via
an inbound cross-repo report.)


**Why the exemption is backwards.** The scoped `git add -- <paths> && git commit -- <paths>`
compound shape — the one already escalated to deny — is the shape an author uses when they are
*already practicing* scoped-commit discipline. The solo bare `git commit` — advisory-only — is the
shape with zero staging discipline behind it, and it is the shape that actually produced the
provenance-corrupting sweep. Enforcement is currently strongest on the callers already complying
and weakest on the callers who are not; that inversion is the defect, independent of any residual
false-positive-rate question.

**Decision.** Check 7 gains the same touch-list comparison Check 6 already performs (same module,
same data — not a second implementation): resolve the session's own touched-paths set, diff it
against the currently-staged paths, and treat a non-empty "staged but not mine" residue the same
way Check 6 does — a scope-warnings log entry plus a `COORDINATOR_SCOPE_STRICT`-gated deny, not an
unconditional advisory. This does not flip strict mode on globally (§ 's warn-before-deny
soak gate still governs that separately); it removes the asymmetry between two checks in the same
module that read the identical hazard and reach different postures for no reason tied to signal
availability.

**What this ruling does NOT do.** It does not touch 's structural floor (`git add -A` /
`.` / `-u` stay hard-denied) and it does not change the scoped-commit default (). It rules
narrowly on Check 7's own exemption rationale.

**Implementation is the coordinator engine's** (own `bash_guards` dispatch-checks module) — this
doctrine-plane record is the ruling the engine implementation should read, per / both being
doctrine-plane decision records. Route the code change onward via cross-repo memo, pinned to the sender's
cited engine-tree SHA; this repo carries no copy of that module to edit.

**The second, smaller ask in the same memo — `git add -A -- <explicit paths>` being denied when
staging a rename/deletion whose source path is already off disk — needs no guard change.** The
scoped, already-documented recipe is `git mv src dst` (stages both halves of a rename atomically,
no `-A` involved — see § Rename Mechanics above) or, for a bare deletion of an already-vanished
tracked path, `git rm -- <path>` (see § Atomic `git add` — a Stale Pathspec Fatals and Stages
NOTHING above). Neither needs `-A`, so 's matcher does not need a carve-out for this case;
the gap was in this page's discoverability, not in the guard.

---
