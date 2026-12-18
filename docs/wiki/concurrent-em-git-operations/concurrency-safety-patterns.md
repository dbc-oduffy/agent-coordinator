---
title: Concurrency safety patterns
created: 2026-07-12
type: doctrine
related:
  - ~/.claude/CLAUDE.md § Concurrent-EM Git Operations
  - page `cross-repo-fleet-contract.md` under `<content-root>/docs/wiki/` (`<content-root>` = `machine-local get repos.content_root`; O_EXCL collision-guard prior art)
---

<!-- RAG-bait: silent-overwrite fix, O_CREAT O_EXCL retry-with-suffix, fail-loud vs fail-quiet caller
     contract, singleton-to-shard conversion, session-keyed append-only artifact, TOCTOU promoter
     ordering, disjoint-decision vs disjoint-write safety argument -->

# Concurrency Safety Patterns

This page collects reusable patterns for making multi-writer artifacts safe under concurrent access —
distinct from any single incident's fix, these are shapes worth reapplying whenever a new "two sessions
can write the same file" surface is discovered.

**Before adding a new guard to this surface, run the necessity test in
[`guard-proportionality.md`](../guards/guard-proportionality.md).** Most of what a coordination guard wants to
prevent, the layer below — git's index lock, an `O_EXCL` create, an append-only shard — already
prevents. A guard that names no failure surviving that layer, or that holds for longer than the
operation it protects, is the standing-guard antipattern rather than a concurrency pattern.

## Pattern: bounded-retry-with-suffix for terminal (non-retrying) callers

When a **terminal caller does not itself retry** on a write collision, a bare `O_CREAT|O_EXCL` guard
that fails loud on collision is the WRONG default — it silently drops the caller's data, since nothing
upstream will retry the write. Use instead:

1. `O_CREAT|O_EXCL|O_WRONLY` create attempt.
2. On `FileExistsError`, retry with an incrementing numeric suffix (e.g. `<name>-1`, `<name>-2`, ...),
   bounded (e.g. ~1000 attempts).
3. Fail-loud is reserved for retry-cap exhaustion only — not for the first collision.

**Contrast** with `cross-repo-memo`'s `O_EXCL` collision guard (`cross-repo-memo:926-938`), which CAN
fail-loud on first collision, because its caller is designed to retry (a different sender picks a new
slug and resubmits). The discriminator is the caller's own retry contract, not the artifact type: same
`O_EXCL` primitive, opposite failure posture, because the calling contexts differ.

**Under an append-only contract, prefer creation-exclusivity over replace-atomicity to close a
check-then-write race.** A lockfile, or a hardened temp-file + `os.replace` path, is the wrong
instinct when the target contract is append-only: `os.replace` SUCCEEDS on collision, which is
exactly what makes the race silent — nothing built on top of a successful replace can detect that
it silently clobbered a concurrent writer. `O_CREAT|O_EXCL` makes the collision loud instead of
silent: the `FileExistsError` IS the collision detection. Reach for creation-exclusivity first
whenever the artifact is append-only; reserve replace-atomicity for genuine singleton-overwrite
semantics where the last writer is supposed to win.


## Pattern: singleton-to-session-shard conversion for high-concurrency multi-writer artifacts

When a singleton file has enough concurrent writer surfaces that overwrite races are frequent (rule of
thumb: many distinct writer call-sites, not just "two sessions happened to collide once"), converting
the singleton to **session-keyed append-only shards** is the right fix — not a smarter lock on the
singleton. Shape: `<nanos>-<sid>` naming (mirrors `coordinator-write-review-trail.sh`), reader selects
most-recent-for-my-session.

**This is disproportionate for low-writer-count artifacts.** A file written by exactly one
writer-per-ceremony (a regenerable rollup like a `pending-release.md`-style summary) that races only in
the rare case of two ceremonies running concurrently is a **transient, non-destructive** race — treat it
as a different severity class from a permanent silent-data-loss singleton with many writer surfaces
(e.g. a project-tracker-style file with ~10 writer surfaces). For the low-writer-count case, a
render-from-structured-queue redesign (derive the rollup from an underlying append-only source at read
time) is the more proportionate fix, not shard-conversion.


## Pattern: two overlapping-scan promoters need an explicit disjoint-WRITE argument, not just disjoint-decision

When two promoters/sweepers scan the same underlying set (e.g. a crash-orphan liveness reaper and a
deliverable-shipped promoter, both scanning `consumed/in_flight` items) but make different decisions on
each item, it is tempting to assume disjoint decisions imply safety under interleaving. **They do not,
on their own** — disjoint-DECISION does not establish disjoint-WRITE safety; two promoters can both
decide to act on the same item under a race and stomp each other's write even though their *decision
logic* never overlaps.

Argue safety explicitly via:

1. **Ordering** — run the more-specific closer BEFORE the general reaper, so the general pass only ever
   sees items the specific pass has already resolved.
2. **A TOCTOU re-read-immediately-before-mutate guard** — re-check the item's current state right
   before writing, not just at scan time, so a state change between scan and write is caught rather than
   blindly overwritten.

Both must be present and stated as an explicit argument in the design — "the two promoters have
disjoint decisions" alone is not a safety proof.


## Pattern: baseline a concurrency/timing test 6+ times before attributing a failure to your change

A concurrency or timing test that fails after your change is NOT evidence of a regression until
you have re-run the **untouched baseline** enough times to characterize its own flakiness. A
3-run sample is not a baseline — it routinely passes on the pre-change version by luck, which
frames a pre-existing flaky test as your regression.

Before concluding regression-vs-flaky on any concurrency/timing test:

1. Run the untouched (pre-change) version **6+ times**, not 3.
2. Capture **every** failing case across those runs, not just the one you happened to notice —
   the failure signature tells you whether it's your change or the test's own timing window.
3. Read the failing test's own documentation: a function that documents benign duplicates
   cleaned at consumption (the T20/T22 shape) is telling you the observed dupe is expected, not
   a defect your change introduced.

The asymmetry to internalize: a passing small sample proves nothing about a timing test; a
captured failure signature across a wider sample is what discriminates. (case: 2026-07-05 —
a T20/T22 pre-existing flake nearly mis-attributed to an unrelated change on a 3-run sample.)

## Pattern: a failed batch operation is not proof it did nothing

Error-handling code often encodes an unstated assumption that a failed batch operation was
atomic — that an operation returning non-zero left nothing behind. Treat that as a claim to
test, not to reason about: `git add` on a mixed batch can partially stage some paths and then
error on a later one, so a rollback scoped to the failure handler's own "acted" list silently
does nothing when that list reports empty on ANY failure — residue exists on disk while the
bookkeeping says none does.

The general shape: when a failure branch reports "nothing happened," ask what would prove it. If
the answer is a test nobody has written, the branch is a hypothesis wearing the costume of a
fact — and it bites hardest where the residue is invisible to the very bookkeeping meant to clean
it up. A review finding phrased as "this rests on an unverified assumption" is worth converting
into a cheap empirical check rather than leaving as a comment; the ambiguity usually collapses in
one direction the first time someone runs it. (Case: a commit pipeline's rollback, scoped to a
stage helper's reported acted-set, had nothing to undo after a real `git add` partial-failure —
fixed by reconciling post-failure index state directly rather than trusting the acted-list.)

## Pattern: a fire-once sentinel needs atomic claim, not read-then-write

A per-session "only once" cap implemented as `isfile()`-check-then-`touch()` silently fires twice
when the same guard is registered on two delivery surfaces that both run concurrently: both
copies observe "not yet fired" before either writes the sentinel, and both emit. Read-then-write
is not atomic across two independent processes, however unlikely the double-registration looks.

Claim the sentinel atomically instead — `O_CREAT|O_EXCL` — and have the loser of the race
suppress its own emission. Keep non-`EEXIST` write failures emitting (an unwritable sentinel
should degrade toward over-warning, not toward permanent silence). This is the same
creation-exclusivity discipline as the pattern above, applied to a fire-once guard rather than an
append-only artifact — land the fix as a wiki pattern here; it does not authorize editing any
specific hook script from this record alone.

## Concurrency Edges

*Relocated from `scoped-safety-commits.md`.*

### Per-machine files for concurrent writers

For concurrent-writer state (per-machine logs, per-EM scratch), prefer per-machine files (`tasks/<host>/foo.md`) over a shared file with merge logic. Merge conflicts under concurrent EM sessions are pure overhead; per-machine fan-out is cheap.

### Cross-platform locking (cs_claim_handoff and siblings)

`flock(1)` is unavailable on Git Bash for Windows. Use atomic `mkdir <lockdir>` as the cross-platform lock primitive — `mkdir` is atomic in POSIX file semantics on NTFS and returns nonzero if the directory already exists. Pair with `trap 'rmdir <lockdir>' EXIT`.

### Session-init blanket vs. peer scoped staging

Session-init blanket commits (`coordinator-safe-commit --blanket`) previously raced with a peer session's scoped staging — the blanket call could sweep paths the peer was mid-staging. As of 2026-06-22 the blanket path subtracts live-sibling-claimed paths (Foreign set) before staging, so peer-claimed paths are unstaged via `git reset HEAD --` and left in the peer's tree. The residual race is a narrow TOCTOU window: if a peer claims a path in `touched.txt` after the Foreign snapshot but before `git add -A`, that path can still be absorbed. Mitigation: the window closes in milliseconds on a local filesystem; content always survives even if attribution shifts. → see § Carve-Outs and Why for the full escape-hatch semantics of `COORDINATOR_BLANKET_ACCEPT_FOREIGN`.

### Blanket-vs-scoped race detection

The `--blanket` path now subtracts live-sibling-claimed paths before staging (Foreign = sibling `touched.txt` claims − own ∪ agent), so sibling-staged paths are automatically excluded. The calling-skill diff-check (`git diff --cached --name-only` before `--blanket`) remains useful as a belt-and-suspenders: if unrecognized paths are staged and the sibling-subtract didn't catch them (TOCTOU edge), abort and surface to PM. The pre-check is not the sole mitigation — it is a secondary confirmation that the subtract worked as expected.

### Pre-staging reset hazard — `git reset` before explicit-path fallback

When `coordinator-safe-commit` fails mid-flight, the index may already carry foreign-orphan paths the helper staged during scope computation. The fallback recipe (`git add -- <paths> && git commit -m "..." -- <paths>`) trailing-pathspec scopes the **commit** but not the **index** — orphans staged by the failed helper remain in the index and leak into the next commit if the trailing `-- <paths>` is omitted on a later call. **Always run `git reset` (no `--hard`, no paths — clears the index, preserves the worktree) before the explicit-path fallback.** Then `git add -- <paths> && git commit -m "<subject>" -- <paths>` from a known-clean index. Symptom that motivates this recipe: helper exits non-zero, your next plain `git commit -m "..."` (no `-- <paths>`) lands foreign orphans under your subject.

### `git mv` + Edit ordering

`git mv <src> <dst>` stages the rename atomically. A subsequent `Edit` against `<dst>` mutates the working tree only — the staged rename is content-identical to `<src>`, and `git commit -- <dst>` lands the rename without the content change. **Correct order:** `git mv` → `Edit dst` → `git add -- <dst>` → `git commit -m "..." -- <dst>`. Reversed (`Edit src` → `git mv src dst`) is worse: the working-tree edit is silently abandoned by `git mv`, which moves the *index* version of `<src>`. `/pickup` Step 2 (Mutate and Commit) frontmatter-mutation pattern is the canonical example; the same trap fires anywhere a rename and a content edit ship in one commit. (Surfaced in a real incident, with a recurrence shortly after in a domain-plugin deployment.)

### Staged-but-uncommitted files can be absorbed by a concurrent session's blanket sweep

**On a shared work branch, staged-but-uncommitted files get absorbed by a concurrent session's blanket sweep — commit each chunk immediately (tight explicit-path add+commit), and verify that any diff-gate scope count is single-workstream before trusting it.**

*Empirical basis (a real incident from a domain-plugin deployment):* A `/update-docs` sweep commit absorbed C4-3 files that were staged-but-not-yet-committed between the `git add` and the `git commit` in a concurrent session. The content survived on-branch under the sweeper's commit subject, but per-chunk attribution was lost. Separately, a `review-brightline-gate.py --session-id` over-counted (1889 LOC / 10 commits) because both concurrent sessions resolved their session-id from the shared last-writer-wins `.current-session-id` sentinel, conflating their commits and firing a spurious PARTITION-MANDATORY verdict.

**Two rules triggered:** (1) commit each chunk immediately — a staged-but-uncommitted window of any duration on a shared branch is a sweep target; (2) when a brightline/diff-gate count looks inflated, scope it to your own files (e.g. `--session-id` or manually check `git log --oneline -- <your-paths>`) before acting on the verdict. Sister to § Atomic stage+commit gesture (the race window rule) and the `.current-session-id` sentinel note in .

**Scoped-pathspec discipline protects your commit, not your work — it is one-directional.** It constrains what YOU take, never what a peer's blanket commit takes from you. A session that staged and committed by explicit pathspec throughout, with no lapse, was still swept twice in twenty minutes by two different concurrent sessions' blanket commits (`git add -A`), once mid-edit and once between staging and committing — its own plan edits landing inside commits titled for unrelated work. Being disciplined yourself is not a defence against an undisciplined peer; the only mitigation is the timing one above — commit soon after editing rather than batching, and re-verify with `git status` before composing a message, since "no changes added to commit" can mean a peer already took them.

### Staged-but-uncommitted index is contestable — merges and sibling crash-recovery both absorb it

Beyond the blanket-sweep case above, a path-scoped `git add` left uncommitted in the shared index is claimed by two further concurrent mechanisms:

- **Partial-commit-during-merge.** While a merge is in progress, a path-scoped `git commit -- <p>` fails with *"cannot do a partial commit during a merge"* — but the preceding `git add` still STAGED the file. That staged file is then absorbed into whatever session concludes the merge, under the merge commit's subject. Verify staging state after a merge lands; do not assume a staged-but-uncommitted edit stayed yours to commit separately.
- **Sibling crash-recovery finalization.** Pre-staging files mid-ceremony (e.g. `git add`-ing a plan + completion entry during `/workstream-complete` *before* dispatching the code-reviewer, intending to fold them into the terminal commit) exposes them to a peer's crash-recovery heuristic: a concurrent EM sees staged-but-uncommitted files attributable to your session id, assumes your session crashed mid-ceremony, and commits them itself ("finalize peer &lt;sid&gt; crashed ceremony"). Even when the outcome is benign (files land on-branch), per-ceremony attribution is lost and the commit fires before your reviewer returns.

**Rule.** Keep stage+commit atomic (§ Atomic stage+commit gesture) and do NOT pre-stage ahead of a dispatch you intend to fold into a later commit. Stage a file only when you are about to commit it in the same Bash call. Sister to § Concurrent-executor commit absorption and the  blanket-add floor.

### Atomic stage+commit gesture — tool-call boundaries are concurrency windows

Splitting `git add -- <paths>` and `git commit -m "..." -- <paths>` across two Bash tool calls opens a window in which a concurrent EM's `git add -A` / `coordinator-safe-commit --blanket` can sweep your staged index into their commit. Inside a single Bash call, treat stage+commit as one atomic gesture: `git add -- <paths> && git commit -m "<subject>" -- <paths>`. The trailing `-- <paths>` on `git commit` is non-negotiable **for hand-commits from the shared index where the index and worktree agree on your paths** — it scopes the commit by pathspec regardless of what else landed in the index between the `add` and `commit`, closing the cross-tool-call race window. (`lessons.md:43` — `--scope-from` fallback race documented;  inversion driver.) **This is the agree-case discriminator of , not a special exception to it** — the race this paragraph closes is real and the trailing pathspec still closes it, but only while index and worktree agree. If you deliberately staged something the worktree doesn't match (partial-hunk staging, `git apply --cached`, an automated op's private `GIT_INDEX_FILE`), dropping the trailing pathspec is instead the correct form — see  and § The trailing pathspec reads the WORKTREE below.

### Name FILES in the pathspec, not a directory

`git add -- state/ && git commit -m "x" -- state/` is DENIED by the commit-scope guard, with
the message "this 'git commit' names no scope" — which is false about that command. The same
command spelled with file operands passes silently. A directory operand is read as a sweep, so
the scoped form falls past the guard's scoped-form early return and inherits the bare-commit
deny's text.

Spell the pathspec as files. When a refusal reads "names no scope" against a command that
plainly names one, that is this defect — do NOT retreat to a bare `git commit`, which is the
shape the guard currently permits (its index probe reads the guard process's cwd, not the
command's, so it fails open). Engine-side, in the engine repo's
`coordinator_core/bash_guards/dispatch_checks.py`.

### `git commit` without trailing `-- <pathspec>` is unsafe on shared branches

Path-scoped `git add` does not protect the commit. A concurrent EM's `git add -A` between your `add` and `commit` lands their staged files under your subject. **Always pass `-- <paths>` to `git commit` on shared branches when the index and worktree agree on those paths**, even after a clean `git add -- <paths>`. The trailing pathspec is the only deterministic scope guarantee under concurrent index mutation, for that case. Recurrence is the signal: this rule re-fires faster than the documentation reaches the EM at commit time — keep the trailing pathspec the default in skill bodies and dispatch prompts. **It stops being safe the moment you've deliberately staged content the worktree doesn't match** () — this framing is for the ordinary hand-commit case against an index that agrees with the worktree; index/worktree divergence for the named paths, whoever caused it, is the named carve-out — see  and § The trailing pathspec reads the WORKTREE below.

### The trailing pathspec reads the WORKTREE — index/worktree divergence for the named paths must NOT pass it (FORWARD-B; generalized by )

**Rule.** Both halves of the stage+commit gesture — `git add -- <paths>` and `git commit -m "..." -- <paths>` — read **working-tree** content for the named paths, not the index. The scoped-pathspec form closes absorption of a foreign *staged index entry* (§ Atomic stage+commit gesture, § `git commit` without trailing `-- <pathspec>` is unsafe on shared branches), but it does NOT close absorption of foreign *worktree* content sitting on paths you've deliberately staged something else onto.

**The triggering condition is index/worktree divergence for the named paths, whoever caused it — not "an automated op with a private index."** That framing was the boundary this section originally drew, and it is too narrow: an automated op holding its own private `GIT_INDEX_FILE` is one way to produce divergence, but a human EM produces the identical hazard by staging a partial hunk (`git apply --cached`) on the ordinary **shared** index — no private index involved. Whenever the index for a path holds content the worktree does not match, the trailing pathspec silently discards the divergence and re-reads the worktree instead. See  for the full ruling and the discriminator to apply before choosing a commit form.

**Carve-out, not a reversal.** Once you've established the index and worktree diverge for your paths (correctly staged, correctly scoped), passing `-- <paths>` silently overrides your staging — it re-reads the shared worktree and absorbs whatever foreign edits happen to sit on those paths. So the trailing pathspec is not the fix here. **Neither is a bare pathspec-less `git commit` against the shared index** — that was this carve-out's original prescription (verify via `git diff --cached --name-only`, then commit with no pathspec) and it was withdrawn the same day, in the  amendment below: the shared index stays mutable by peers between your check and your commit, a real TOCTOU window, not a theoretical one. The form that actually closes the hazard is a **private index**, isolated from concurrent mutation for the whole build-verify-land sequence — invoke `ceremony.commit_v2` (`coordinator_core/git/commit.py` :: `commit_paths`; it builds the tree from the paths you name, so divergence never arises) or hand-roll the recipe at §  if the op isn't available. A plain `git commit` is not a substitute for the op. The scoped-pathspec guidance elsewhere on this page stays correct for the ordinary hand-commit case (index and worktree agree) — this carve-out applies only when you've deliberately created divergence.

*Empirical basis — two instances, no private index required for the second.* (1) The coordinator engine's `archive_and_commit` op followed exactly the recommended `git add -- <paths> && git commit -- <paths>` form and laundered 34 hand-edited memo frontmatter changes into commits stamped `[fleet.archive_actioned_memos]`. It held a private `GIT_INDEX_FILE` the whole time; the trailing pathspec overrode it. the engine repo named the hazard **FORWARD-B (worktree vector)** and amended its own decision record accordingly — FORWARD-B sits on the same DIRECTION axis: FORWARD is "op absorbs foreign *staged* work" (closed by the scoped pathspec); FORWARD-B is the same direction, different vector — foreign *worktree* content on paths the op owns. Their fix was subtractive: drop the trailing pathspec, let the private index be the scope. Adding `git add` in front does NOT help, for the reason above. (source: a cross-repo memo from the engine repo's EM.)

(2) A later incident, no private index at all: a human EM on this repo detected a hunk entanglement, unstaged the file, filtered the diff to its own hunk, and `git apply --cached`'d it so the ordinary shared index held exactly the right content — then ran `git commit -m ... -- <paths>` and the trailing pathspec discarded the careful staging, re-reading the worktree. Two hunks belonging to a concurrent session landed under the wrong subject. The detection was correct, the staging was correct, and the commit form threw the work away — see  below for the ruling this incident produced.

(3) A recurrence of (2) four days later, same repo, this rule already documented: partial-stage via `git update-index --cacheinfo` (hold HEAD-plus-one-row), then `git commit -- <paths>` — the trailing pathspec re-read the worktree and discarded the hand-staged content anyway, because the guard's divergence warning was read as advisory. Two peer tripwire rows (`THE-LEDGER-ROW-IS-THE-ONLY-LOE-INPUT`, `SIZING-APPETITE-ANCHOR`) were swept into  alongside the intended one. The takeaway beyond the ruling itself: a `--` pathspec and a hand-staged index are mutually exclusive by construction, not merely a caution — if you partial-stage on a shared tree at all, build the commit in a private `GIT_INDEX_FILE` and never pass a trailing pathspec, full stop, rather than trusting your own care in staging.

**Sister sections.** § Atomic stage+commit gesture and § `git commit` without trailing `-- <pathspec>` is unsafe on shared branches both prescribe the trailing pathspec for the shared-index case this carve-out doesn't cover. § `git commit -- <paths>` pathspec silently drops modified-tracked files when mixed with new untracked files is a *different* hazard (pathspec/rename-detection asymmetry on mixed tracked/untracked state, not worktree-vs-index divergence) with a different remedy on a shared branch — its Discipline paragraph resolves to a **split, still-pathspec'd** commit (one commit per state, each keeping `-- <paths>`), not to dropping the pathspec. The bare-commit-from-staged-index shape ("let the staged index drive the commit") that section documents is a single-session-tree fallback only, not a second carve-out alongside this one.

### An EMPTY trailing pathspec means "whole index", not "nothing" — guard the empty case

The trailing `-- <paths>` guarantee above inverts dangerously when `<paths>` is empty. **`git <cmd> -- ` with zero trailing paths reverts to whole-index / all** — it does NOT scope to nothing. When code splits one path set into a narrower gate-scope set and a wider commit set (e.g. a swept-rename split, a deletion gate over a computed subset), the empty-subset branch is a footgun: emitting a bare `-- ` re-includes exactly what the scoping was meant to exclude, re-tripping the very hazard the split existed to prevent. **Rule.** Any code that computes a pathspec array and passes it to `git add`/`git commit`/`git diff -- "${arr[@]}"` MUST take an explicit skip-when-empty branch — never fall through to a bare `-- `. Corollary: relaxing a `>=1 path` precondition retroactively makes previously-safe empty-array expansions crash under `set -u` on bash < 4.4 — re-audit every array the old precondition guaranteed non-empty. (Source: `wsc-commit.sh` swept-rename split; F3 re-trip on the swept source. [universal])

### Concurrent-executor commit absorption — never call the helper in parallel

Parallel executors must NOT each call `coordinator-safe-commit` (or any touched-files-aware helper). Empirical failure mode (`lessons.md:207`, the absorbing commits): 4 of 6 simultaneous helper invocations bundled into one commit, 46 unrelated dirty files from concurrent workstreams swept under one bug-fix subject. **Pattern:** fan-out executors do their work and stop without committing; EM serializes commits with plain `git add -- <paths> && git commit -m "..." -- <paths>` after the fan-out completes. No-pathspec commits issued from inside a concurrent executor will absorb sibling pre-staged work — the helper's session-detection cannot win this race under N-way parallel callers ( driver).

<!-- src: plan05-016 -->
**Named-skill instance — `/dogfood` tier commit discipline.** `coordinator:dogfood`'s super-skill is a concrete, named application of this pattern: commit doctrine is tier-dependent and EM-serial under fanout, non-negotiable. `--narrow` (single-committer tier) has the EM commit directly via `coordinator-safe-commit`. `--broad` and `--shakedown` (autonomous, multi-executor tiers) hold executors to edit-and-report only — no executor-side commit — with the EM serializing all commits at wave gates in a single fused Bash call. Same rule as above, restated per-tier so a skill author copying `/dogfood`'s shape doesn't have to re-derive it from the general principle.

### "no changes added to commit" — reflog probe before retrying

`git commit -m "..."` returning *"no changes added to commit"* when you know you just staged work means a concurrent session's commit landed between your `add` and `commit` and swept your staged index. The work is not necessarily lost — it survives in the reflog. **Probe sequence:**

```bash
git reflog --date=iso | head -20            # find the foreign commit's parent
git stash list                              # check for auto-stashed state
git fsck --lost-found                       # last-resort dangling-blob recovery
```

Identify the sibling commit; if it absorbed your files, those files are now in `HEAD` under the wrong subject — verify with `git show --stat <foreign-sha>`. Resolution: cherry-pick or amend the foreign commit's message (PM call), or revert+redo. Do NOT blindly retry `git add && git commit` — repeats the race.

### `git commit --amend` with no pathspec on a shared tree can destroy a sibling's already-landed commit


A confirmed real incident: a session "repaired" what it believed was its own mis-authored
commit subject by running `git commit --amend` with no trailing pathspec — on a shared branch,
`--amend` with no pathspec rewrites *whatever HEAD currently is*, which by that point was a
sibling session's already-landed commit. The amend silently destroyed the sibling's commit
message and content attribution. This is the same commit-hesitancy anti-pattern class as the
incident cited above (§ Touch-Tracker / orphan policy), but with `--amend` as the
destructive verb instead of a no-pathspec `add`/`commit` — **never run `git commit --amend`
without first confirming (`git show --stat HEAD`) that HEAD is actually your own most recent
commit**, not a sibling's, on any shared `work/*` branch.

### `@`-prefixed commit-subject corruption — a PowerShell here-string authored inside a POSIX-sh Bash tool


A fleet-wide defect observed on two independent commits across sessions: authoring a commit
message via a PowerShell here-string (`-m @'...'@`) inside the POSIX-sh **Bash tool** degrades
the leading `@` to a literal token in the committed subject line, because the Bash tool's shell
does not understand PowerShell's `@'...'@` here-string syntax — it's a cross-tool-shell-dialect
mismatch, not a `git` bug. **Rule.** Never author a commit message using PowerShell here-string
syntax when the invoking tool is the POSIX-sh Bash tool; use the single-quoted heredoc pattern
in § Commit Message Mechanics below instead, which is dialect-correct for the shell actually
running the command.

### Stage Bug-Sweep Fix Edits the Moment Each Lands

*Source: a real incident from a domain-plugin deployment.*

Unstaged edits are indistinguishable from unowned dirt on a shared branch. A sibling EM's authorized blanket-sweep ceremony (`coordinator-safe-commit --blanket` from `/update-docs`, `/workstream-start`, etc.) will absorb any unstaged changes it encounters — **unless** they are tracked in the sibling's own `touched.txt`. The `--blanket` path subtracts live-sibling-claimed paths (Foreign = sibling-claimed − own ∪ agent-claimed) before staging: paths the sibling session claims are unstaged via `git reset HEAD --` and left untouched. The residual hazard is a narrow TOCTOU window: if a sibling session claims a path in its `touched.txt` *after* the blanket sweep's Foreign set is snapshot but *before* the sweep's `git add -A` runs, the path can still be absorbed. This window is deliberately un-locked to preserve autonomy; the content survives in the tree even if attribution shifts. → see § Carve-Outs and Why for the full escape-hatch semantics of `COORDINATOR_BLANKET_ACCEPT_FOREIGN`.

**Rule.** Stage each bug-sweep fix edit immediately after landing it: `git add -- <edited-paths>`. Do not let fixes accumulate unstaged across tool calls on a shared branch. A staged fix is claimed; an unstaged fix is contestable. The sibling-subtract is a safety net, not a substitute for immediate staging discipline.

### Post-commit `git show --stat` verification on shared branches

Path-filtered `git status` lies under concurrent EMs — the filter hides foreign files the index actually carries. **After every commit on a shared branch**, run `git show --stat HEAD` and confirm the file list matches your intent. The unfiltered `git diff --cached --name-only` is the pre-commit equivalent. Subject says one workstream, diff contains another is the failure mode this catches — it's invisible without the post-commit audit.

### Sibling-sweep audit pass after high-concurrency dispatch (N>5)

After any fan-out with N>5 concurrent executors on a shared branch, run a `git log -p --since="<dispatch-start>"` audit before merging. Look for: commits whose diff exceeds the subject's stated scope (sibling absorption), "ghost" commits with no clear workstream attribution (helper-attribution race), and orphan files dropped by the touched-tracker. Recurrence rate is empirical: lessons.md:502 (a mise dispatch) and lessons.md:207 (a bug-blitz) both produced ghost commits at this scale. The audit is cheap (5-15 min `git log -p` read); the alternative is shipping cross-workstream contamination to main.

### `freeze-review-diff` filters by path, not by author — a review-dispatch brief inherits every peer commit on those paths

`freeze-review-diff` (and any diff-range tool that scopes by pathspec rather than by author or session) answers "what changed in these paths," not "what did my session change." On a shared branch, a dispatch brief that describes the diff as "its own commits" hands the reviewer every peer commit that touched the same paths too — the filter has no notion of whose commit it is. A brief that undersells or omits a peer's commit from that range lets a reviewer wave through unreviewed peer work as though it were covered by the review it's actually performing.

**Rule.** When dispatching a review off a path-filtered diff range on a shared branch, enumerate the actual commit SHAs in scope (`git log --oneline -- <paths>` over the range) and name them explicitly in the brief, rather than describing the range only as "my commits on these paths." A reviewer that trusts the brief's framing over the range's actual contents will certify commits nobody reviewed.

### Stash-and-reset hook recovery after concurrent-EM sweep

Coordinator stash-and-reset safety hooks (when active) can swallow Edit'd files that landed between concurrent EMs — Session B's `git reset` after stash-pop silently absorbs Session A's working-tree edits if A's edits arrived between B's `stash push` and `stash pop`. **Recovery probe (run BEFORE retrying the failing commit):**

```bash
git stash list                              # check for stash entries you didn't author
git fsck --lost-found                       # dangling blob recovery
git reflog --date=iso                       # find the reset that swallowed your edits
```

If a dispatch return leaves substantive work on disk but it's missing from git history, that's the tell to fall back to the recovery probe above; genuinely empty working-tree presence means redispatch instead.

### Large unstaged diff in shared files = active peer session

Discovering >100 LOC of unstaged changes in a shared plugin/skill/doctrine file you didn't edit means another EM is actively working in this tree. Do NOT fix-forward their broken intermediate state, do NOT `git stash` (you'll bury their work and they won't find it), do NOT `git checkout -- <path>` (destroys their work). Surface to PM ("active peer detected on `<path>` — pausing edits on this surface"). Acceptable: edit unrelated files, run read-only tooling, write to your own tasks scratch. Resume the shared surface after the peer commits or hands off.

### `git stash pop` after a no-op push applies a STALE unrelated stash

If you run `git stash push` and git reports "No local changes to save" (a no-op), the stash stack is unchanged. A subsequent `git stash pop` will apply whatever the most-recent stash entry is — which may be an unrelated stash from a prior workstream, silently polluting your working tree. **Never pop blind.** Alternatives: (a) check `git stash list` before any pop; (b) use `git checkout <commit>^ -- <path>` to isolate a committed change cleanly instead of stash-and-pop; (c) name stashes with `git stash push -m "<description>"` so the content is identifiable before popping.

*Source: a real incident, since promoted to universal guidance.*

### EM hand-editing a file a dispatched agent is concurrently editing — the two-writer race on one file

The whole concurrency catalog above is EM-vs-EM (two interactive sessions sharing a working tree). There is a second two-writer shape that is NOT EM-vs-EM: the **EM and one of its own dispatched agents (reviewer, executor) both editing the same file at the same time.** When the EM dispatches a reviewer to apply its own findings into a plan/spec and then *also* hand-adds rows to that same file mid-flight, the two write streams race — and a commit fired between the two writes can capture both, silently producing duplicates (e.g. two AC rows with the same ID).

*Incident.* The EM hand-added AC rows to a plan while a dispatched reviewer was adding the same rows; a mid-flight commit captured both write streams and landed duplicate AC IDs. It self-healed only by luck (the duplicate was visually obvious on the next read); the failure shape is silent.

**Rule.** When a reviewer or executor owns a file for the duration of its dispatch, the EM **holds that file** — does not hand-edit it until the agent returns. Fold the EM's intended additions into the dispatch brief instead, or wait for the return and add them then. This is the same "active peer detected on `<path>` — pause edits on this surface" discipline as the EM-vs-EM § Large unstaged diff rule above, applied to the EM-vs-own-agent case: a file under active agent authorship is a contested surface even though the other writer is a subagent, not a sibling EM.

**Verify before committing any file an agent touched concurrently.** Run a uniqueness grep (duplicate IDs, duplicate rows, duplicate frontmatter keys) on the file before staging it. A self-dispatched agent's edits and the EM's edits both landing in one commit is the signature; the uniqueness grep is the cheap catch the luck-dependent visual read should not be relied on to replace.

*Source: sibling-repo `state/lessons/` (central-promoted). Distinct from § Concurrent-EM Git Operations (EM-vs-EM commits) — this is the EM-vs-agent two-writer race on a single file.*

### Edit-out/commit/edit-back to scope a sibling's uncommitted change is unsafe

Manually editing a shared file to remove a sibling EM's uncommitted change, committing, then editing it back is a hazardous scope-isolation technique. If a concurrent session commits the sibling's change between your edit-out and your commit, your edit-out commit becomes a silent revert of their work when it lands. Prefer committing shared files wholesale when the sibling's change is a legitimate in-progress edit on the shared surface, or use the § Committing the Union dual-credit procedure (commit the union, credit the sibling in the commit body, relay to their EM) when the hunks cannot be cleanly separated — never a `git stash` round-trip, which is a whole-tree operation against every live peer (§ ). The edit-out/commit/edit-back pattern has no concurrency-safe execution window on a shared branch.

*Source: self `state/lessons/`.*

### Isolating a file for dispatch when a sibling EM holds uncommitted edits on it

The "active peer session" rule above is the read-side detect; this is the write-side hygiene when an EM dispatches an executor against a file a sibling EM has uncommitted edits in. A pathspec-scoped `git stash push -- <paths>` / `git stash pop` "isolate, then restore" primitive is retired: a stash round-trip on a path is still the  path-scoped class, and popping it back races the sibling's own commit exactly as the general stash-pop hazard does (§  Recovery). Use the § Committing the Union dual-credit procedure instead: dispatch the executor against the file as it stands (do not stash it out of the way), and on return commit the union explicit-path with a `NOTE:` crediting the sibling's hunks and a one-line PM relay so their EM does not re-commit them. Where the two sets of edits land in cleanly separable hunks, build your own hunk as a private staged blob (§ The hunk limit) instead of taking the sibling's bytes at all. Surfaced by multi-src C3 vs sibling C6 on `mcp/project_rag_server.py` + `paths.py`.

### Pause-snapshot attribution trailer

PM-directed "pause and snapshot" blanket commits (intentional working-tree captures across sibling EMs) are legitimate, but they launder unauthorized substrate changes into history if the commit message attributes them via narrative prose. an incident commit on a sibling repo captured ~940L of `cli.py` deletion (engine-index/doctor/bp-lint/probe-readiness) with no plan-or-handoff authorization in either repo; the commit message's "Spans Wave-2b cli.py port-out" attribution was author reconstruction, and three EMs each surveyed and disclaimed authorship. **Schema:** pause-snapshot commits carry a structured `Substrate-changes-attribution:` trailer. Each path-cluster that the snapshot touches gets a named source (handoff path, plan SHA, sibling EM session id) OR the literal value `unattributed` if no source can be cited. Downstream readers MUST NOT accept narrative-prose attribution at face value; the structured trailer is the only auditable record. The point of `unattributed` is to make the absence-of-attribution explicit rather than concealed in prose — surfaces forensic auditing during merge-to-main review.

Trailer example:

```
Substrate-changes-attribution:
  server.py: handoff state/handoffs/<workstream>/multi-src.md
  cli.py: unattributed
  scripts/download-*: handoff state/handoffs/<workstream>/addon-pickup.md
```

(Surfaced by the incident commit post-mortem.)

### `git commit -- <pathspec>` drops mixed new+modified-tracked files silently

`git commit -m "..." -- <paths>` applies the pathspec as a *filter on the index*, and the filter interacts with file state in a way that silently drops paths. When `<paths>` mixes brand-new (untracked-but-just-`git add`ed) files with already-tracked-modified files, a pathspec-scoped commit can land the tracked modifications but omit the new files (or the reverse) depending on what was staged at commit time — the commit subject claims the full set, `git show --stat HEAD` shows a subset. **Rule.** After any `git add -- <paths> && git commit -m "..." -- <paths>` that mixes new and modified-tracked files, run `git --no-optional-locks status` and `git show --stat HEAD` and confirm every intended path landed; a `commit-message-says-X-but-diff-says-Y` gap is the silent failure shape. Pairs with § "Post-commit `git show --stat` verification on shared branches" — that rule catches sibling absorption; this one catches your own pathspec dropping a path it should have carried. (source: a real incident on a sibling repo.) **Same underlying bug as** § "`git commit -- <paths>` pathspec silently drops modified-tracked files when mixed with new untracked files" below — that section's Discipline paragraph gives the shared-branch-safe fix (split into two scoped, still-pathspec'd commits), which composes with the post-commit verification here rather than replacing it.

### Exec-bit does NOT survive a pathspec commit — chmod the worktree, not just the index

`git update-index --chmod=+x <path>` sets the executable bit *in the index only*. A subsequent `git commit -m "..." -- <path>` (trailing pathspec) **overrides the staged index mode with the worktree mode** — so if the worktree file is still mode `0644`, the committed blob is `0644` and the `--chmod=+x` is silently discarded. The exec bit appears set right up until the pathspec commit unsets it. **Rule.** To ship an executable bit, `chmod +x <path>` on the *worktree* file (not just `git update-index --chmod`), then commit; verify the committed mode with `git ls-tree HEAD -- <path>` (expect `100755`, not `100644`). Distinct from § "`git mv` + Edit ordering" (working-tree edit vs staged rename) — this is the file *mode* being sourced from the worktree at pathspec-commit time, the same way file *content* is. (source: a real incident.)

### Smoke-testing commit primitives without `--dry-run` is the executor failure the gate prevents

Running `coordinator-safe-commit` (or a bare `git commit`) to "see what it does" on a live shared tree — without `--dry-run` — is the same eager-helpful pattern the scope gate exists to catch in executors: a smoke test that actually commits absorbs whatever is dirty/staged in the tree into a throwaway commit under a meaningless subject. **Rule.** Probe commit primitives with `--dry-run` (`coordinator-safe-commit --dry-run "subject"` shows the staged+computed scope without committing); never invoke a real commit to inspect behavior on a shared branch. The dry-run path is the designed inspection surface — see § "Dry-run preview". (Source: the meta-repo.)

### Rename pathspec must include both sides

`git mv A B && git commit -- B` leaves A's staged deletion *orphaned* — the commit applies pathspec `B` only, so the deletion of `A` remains in the index after the commit and surprises the next `git status`. Pathspec must enumerate both sides of the rename: `git commit -- A B`. Distinct from § ``git mv` + Edit ordering` above, which is about working-tree edit ordering around the rename; this is about commit-scope enumeration after the rename is staged. Existing `feedback_git_commit_explicit_path` covers pathspec discipline generally but doesn't enumerate the rename-shape gotcha — recurring on a `git mv` within a scoped commit in a domain-plugin deployment.

---

## Exec-Bit Mechanics — Windows `core.fileMode=false` and Pathspec Commit Hazards

*Relocated from `scoped-safety-commits.md`.*

### `git commit -- <pathspec>` overrides the staged index mode with the worktree mode

**Rule.** `git update-index --chmod=+x <file>` sets the index entry to mode `100755`, but `git commit -m "..." -- <file>` re-reads the **worktree** mode for the named paths and applies it to the committed tree object — the staged index mode is ignored. On Windows with `core.fileMode=false`, the worktree mode is always `100644` regardless of the actual filesystem bit, so the staged `100755` is silently reverted. The commit appears to succeed (`git ls-files -s` shows `100755` in the index), but `git ls-tree HEAD <file>` shows `100644` — the mode change was dropped.

*Empirical basis (bin-cli-sh-shebang-polyglot C6):* Staged an exec-bit fix via `git update-index --chmod=+x <f>`, then ran `git commit -- <f>`. Reported "nothing to commit"; HEAD kept mode `100644`. The index showed `100755` so the repo-wide pre-commit exec-bit check passed green, masking the miss.

**Correct mechanics for exec-bit commits:**

Option A — also `chmod +x` the worktree file so worktree == index:

```bash
chmod +x <file>
git update-index --chmod=+x <file>
git commit -m "<subject>" -- <file>
```

Option B — commit the staged mode via a private index, never the shared one:

A bare pathspec-less `git commit` reads the **shared** index — exactly the form §  above
retracts as unsafe on a shared branch (a peer can stage between your check and your commit). That
retraction stands; Option B does not reopen it. What Option B actually needs — landing the staged
`100755` without the trailing pathspec re-reading the worktree's `100644` — is the same private-index
mechanism 's diverge-case already uses, for a different reason:  isolates from the
shared index to avoid absorbing a peer's staged *content*; here it's to avoid a trailing pathspec
re-reading the worktree's *mode*. Same tool, different hazard. Use `ceremony.commit_v2`
(`coordinator_core/git/commit.py` :: `commit_paths`) — it builds the tree from the paths it is given (preserving the staged
`100755`) and never touches the worktree mode. Where the op isn't reachable, the hand-rolled private-index
recipe in  above is the fallback: run `git update-index --chmod=+x <file>` first so the private
index inherits the `100755` entry, then follow that recipe verbatim (`GIT_INDEX_FILE`-scoped `add`,
`write-tree`, `commit-tree -p <old>`, 4-argument compare-and-swap `update-ref`) — never a pathspec-less
commit against the shared index.

**Verify the landed mode with `git ls-tree HEAD <file>`**, not `git ls-files -s` — `ls-files -s` reads the index (which shows `100755` correctly), not the committed tree object.

### Pre-commit exec-bit hook fires on modifications, not on new-file additions

**Rule.** The `coordinator-precommit-exec-bit-check` hook only fires on modified `.sh` files, not on first-time additions. A freshly committed `.sh` file slips through as `100644` even when all sibling bin/ files are uniformly `100755`.

*Empirical basis (workstream-complete-self-clean):* Two new `.sh` files (`check-workstream-complete-deletion-blocks.py`, `run-smoke.sh`) committed via `git commit -- <pathspec>` landed as `100644`. The hook did not fire on new-file additions; it caught only a subsequent mode-change commit.

**Mitigation.** When adding a new `.sh` file to a bin/ directory, always explicitly stage the exec bit before committing — do not rely on the pre-commit hook to catch the omission at new-file time. Use the Option A or Option B mechanics above.

---

## Rename Mechanics — `git mv` and Explicit-Path Commit Shape

### `git commit -- <new-path>` after `git mv` ships only the add half, leaving the delete staged

**Rule.** After `git mv src dst`, running `git commit -m "..." -- dst` (naming only the new path) commits the addition of `dst` but leaves `D src` still staged in the index. The rename appears as a new file rather than a rename, and `git status` on the next invocation shows the stale deletion of `src` as pending — requiring a follow-up commit to retire the old path.

*Empirical basis (setup-command-triple-collision-cleanup):* Ran `git mv plugins/.../setup.md install.md` then `git commit -m "..." -- <new-path> <other-edits>`. The deleted source was not in the working tree, so passing it errors; omitting it staged only the add half. Encountered twice in one session across sibling repos.

**Correct recipe — enumerate both sides of the rename:**

```bash
git mv src dst
# ... any edits to dst ...
git add -- dst
git commit -m "<subject>" -- dst src   # both sides; git resolves the deletion from the index
```

Alternatively, drop the trailing `-- <paths>` restriction entirely and rely on the staged index (ensure staging hygiene is clean before committing). Distinct from § `Rename pathspec must include both sides` above, which covers the same principle for index-staged renames; this entry specifically surfaces the `git mv` + pathspec shape and the "add half only" failure mode.

---

## Atomic `git add` — a Stale Pathspec Fatals and Stages NOTHING

`git add -- <paths>` is **atomic on pathspec error**: if any one pathspec does not match a working-tree file, the whole `add` fatals (`did not match any files`) and stages *nothing* — not "everything except the bad path". Two common triggers produce this, and both are dangerous because a commit that follows in the same `&&`-chain either short-circuits (dropping your work) or, if pathspec-less, absorbs whatever a peer pre-staged.

### Re-adding a `git mv`'d source path fatals the whole add

After `git mv a b`, the source `a` is not a working-tree file. Running `git add -- a b c` fatals on pathspec `a` and stages **nothing** (atomic). A following pathspec-less `git commit` then commits from whatever is already in the index — on a shared branch, that absorbs peer-staged entries under your subject. **Rule.** Never re-add a `git mv`'d source path. `git mv` already staged both halves of the rename; add only genuinely-dirty *destination* / new paths, always commit with explicit `-- <paths>`, and verify `git diff --cached --name-only` before committing. (Source: doctrine plane, concurrent-EM `work/*`.)

### `git add` of an already-`git rm`'d path fatals and silently skips an `&&`-chained commit

Listing a path you already `git rm`'d in a later `git add -- <paths>` makes git fatal (`did not match any files`) for the same reason — the path is gone from the working tree. If the commit is `&&`-chained after the add (`git add -- <paths> && git commit ...`), the short-circuit **skips the commit entirely**, and only files staged by a *prior* call land. **Rule.** In scoped-commit ceremonies, stage deletions separately (or let the earlier `git rm` stand) and do NOT re-list removed paths in a subsequent `git add`. (Source: doctrine plane.)

Both cases share one discipline: a pathspec list handed to `git add` must contain only paths that still exist in the working tree. Deletions and renames are already staged by `git rm` / `git mv` — re-naming them is not a no-op, it is a fatal that stages nothing.

### A third trigger — a malformed pathspec is NOT always atomic, and never hold staged state across a decision

**The two triggers above (a re-added `git mv` source, a re-added `git rm`'d path) are atomic-fatal-stages-nothing. A generically bad pathspec is not guaranteed to be.** `git add a b c` where `c` is simply a bad/non-matching pathspec has been observed to exit fatal while `a` and `b` are already staged — not "everything except `c`" reverted, but a partial stage left behind. On a shared index, that partial stage then wins over the worktree at the next commit: an archived queue item shipped reading `status: open` because a content flip happened after that partial `add` had already locked in the stale value. The tempting recovery compounds it — `git commit -- <paths>` errors on untracked files ("did not match any file(s)"), so the instinct is to `git add` again, which re-enters the same partial-stage trap.

**Rule.** Never hold staged state across a decision on a shared tree. Make the worktree say exactly what you mean first, then stage and commit that in one call — do not stage some paths, pause to think or re-check, and stage the rest later. Where a batched `git add` genuinely can fail partway, verify with `git diff --cached --name-status` immediately after it, before composing the commit, rather than trusting the fatal/atomic assumption from the two triggers above.

---

## Concurrency Hazards — Shared-Branch Staging Race After Pre-Commit Hook Failure

### Blanket-commit absorption in the window between pre-commit hook failure and retry

**Rule.** When a `git add -- <paths>` + `git commit` sequence hits a pre-commit hook failure, the window between the failure and the retry commit is a concurrency race: a sibling session running `git add -A` or `coordinator-safe-commit --blanket` can sweep all your staged files into their commit under their subject. When you retry, `git status` shows "nothing to commit" — your code is correct on HEAD but misattributed to the sibling's commit message.

*Empirical basis (doctrine-plane follow-up 2):* Had 4 files Edit/Write-staged (snippet, executor.md, tripwires, fan-out-dispatch.py), ran scoped `git add -- <paths>`, hit a pre-commit exec-bit failure on a 5th file. While fixing the exec-bit, a sibling session swept all 5 files under their commit (`chunk-2(executor-no-self-commit-em-only-gate): regression-net test — 12 assertions green`). On retry: "nothing to commit." Confirmed via `git log --all -- <path>` on each file.

**Discipline on pre-commit failure in a shared branch:**

1. Immediately re-run `git --no-optional-locks status` before any retry — the staged snapshot from the failed commit is not durable.
2. Run `git log --oneline -- <path>` on each of your expected files to confirm they haven't been absorbed.
3. Treat the gap between `git add` and `git commit` as a race window that resets at every pre-commit failure; re-stage explicitly from `git --no-optional-locks status` before retrying.

(`--no-optional-locks` avoids the `.git/index.lock` contention a manual `git status`/`git diff` read otherwise adds — it must sit between `git` and the subcommand, or the command hard-fails; `git diff --cached` and `git ls-files -m` don't need it. It earns a place here because this is a genuine forensic step fired only after an incident — a pre-commit failure already happened. A routine "before every commit" git-read mandate doesn't get the flag; it gets cut outright, since a diligent EM reads the tree without being told to.)

This is the consuming-side failure mode of the blanket-add hazard catalogued in § `git commit` without trailing `-- <pathspec>` — your files can be absorbed even when YOUR commit discipline is correct, if a sibling violates it.

---

## Smoke-Testing the Commit Helper — Always Use `--dry-run`

### Running the commit helper without `--dry-run` IS a commit — smoke tests that don't use dry-run ship real commits

**Rule.** `coordinator-safe-commit` commits on the happy path. Invoking it without `--dry-run` to verify it works — or to confirm gate behavior — will land a real commit, including committing any staged content under whatever subject string you passed.

*Empirical basis (doctrine-plane follow-up 8):* Shipped `coordinator-safe-commit --expected-owner em-only` to prevent executor self-commits, then immediately invoked it as a smoke test with `coordinator-safe-commit --expected-owner em-only "test"` (env unset). The gate passed (correct — EM context), and the script ran through to commit, landing Chunk 1's content under subject literally `"test"` . The EM committed exactly the eager-helpful pattern the gate was designed to prevent on the executor side.

**Use `--dry-run` whenever the helper is the unit under test.** PowerShell (Shape W — see
`coordinator/snippets/resolve-coordinator-bin.md`):

    `& "$env:COORDINATOR_SETTINGS_HOME\bin\coordinator-safe-commit.exe" --dry-run "subject"`   # shows scope without committing
    `& "$env:COORDINATOR_SETTINGS_HOME\bin\coordinator-safe-commit.exe" --dry-run --expected-branch <name> "subject"`  # gate test

The EM is subject to the same eager-helpful failure mode the doctrine attributes to executors. The gate is opt-in by caller; a test invocation IS the happy path and the happy path commits.

---

## Branch-Scoped Diff Ranges — Session-Scope vs Branch-Scope on Shared Branches

### Branch-scoped diff ranges become noise on shared-branch concurrent-EM work shapes

**Rule.** Diff ranges anchored to `origin/main..HEAD` (or equivalent branch-scope forms) span all commits from every session that has committed to the shared branch. Under concurrent EM work patterns, a branch-scoped range includes sibling sessions' commits, making workstream-attribution ambiguous and per-session scope analysis unreliable.

**Default any gate or review that uses a diff range to session-scope (session-start SHA to HEAD)**, not branch-scope, when the shared-branch concurrent-EM model is active. Session-scope isolates one EM's commits; branch-scope intermingles all EMs on the branch.

*Empirical basis (a real incident spanning two repos):* Branch-scoped diff range during a workstream-complete review surfaced commits from a sibling session, producing noise in the gate output and forcing manual filtering to recover the workstream's actual diff.

The session-start SHA is available at `.git/coordinator-sessions/<id>/head_at_start`; use `git diff <head_at_start>..HEAD` for session-scoped ranges.

---

## Commit Message Mechanics — Shell-Special Characters in `-m`

### Backticks in `git commit -m "..."` trigger shell command substitution

**Rule.** A commit message passed via `-m "..."` is a **double-quoted shell string** — backtick-quoted words in it (e.g. describing a `` `home` `` param) are run as commands (`home: command not found`) via command substitution, which can corrupt the message or abort the commit. Any message containing backticks, `$(...)`, or other shell-special characters must NOT go through `-m "..."`. Use a single-quoted heredoc piped to `git commit -F -`:

```bash
git commit -F - <<'MSG'
fix(x): correct the `home` param default

Detail lines with `backticks` and $(literals) survive verbatim.
MSG
```

The single-quoted heredoc delimiter (`'MSG'`) suppresses all expansion, so the body is committed literally. (Source: doctrine plane.)

**The hazard is standing, not a one-off slip.** Markdown-style backtick quoting of CLI names, file paths and flags is idiomatic in coordinator commit bodies, so this fires on ordinary, well-formed messages, not just careless ones. It also compounds with this fleet's auto-pushing shared branches: the commit exits 0 and pushes before anyone reads the mangled body, and by the time the hole is noticed, amending would rewrite history other sessions may already have pulled — leave the corrupted message in place rather than force-rewriting shared history over it. The same shell-expansion hazard applies to any other double-quoted shell string carrying markdown: memo bodies, `--summary` flags, agent prompts written via Bash.

### `-m` must precede the `--` pathspec separator

**Rule.** Everything after `--` on a `git commit` line is a pathspec — `git commit -- <paths> -m "<subject>"` parses `-m` and the message text themselves as pathspecs and fails with `pathspec did not match any file(s)` for both. The correct order is `git commit -m "<subject>" -- <paths>` (same rule for `git add`). This fails loudly, but on a batched loop of scoped commits it fails EVERY commit in the batch at once — a nine-commit close-out sequence can land zero commits, with the error output repeating the full message body nine times. (Source: doctrine plane.)

## Detecting Concurrent Work at Pickup / Plan-Time

*Relocated from `concurrent-em-hazards.md`.*

A peer session co-driving your workstream is invisible until you look. Two read-side checks before treating branch state as yours:

- **At pickup.** If the workstream branch shows commits since your orientation point you didn't author, suspect a parallel EM session. Run `git log --since=<handoff-date> --oneline` and `ls archive/ cross-repo/` to surface sibling commits and dropped memos. (Folds into `/pickup` concurrent-EM detection.)
- **Before launching a plan pipeline.** Survey `git log --oneline` on the workstream for concurrent work — a peer may be co-driving the same plan. Grep for sibling plans before reverting "out-of-scope drift" as contamination (it may be a sibling's legitimate in-flight work). (Folds into `/workstream-start` / `/workday-start` concurrent-workstream surfacing.)
- **Peer detection via remotes covers OTHER machines only.** `git branch --branches` is structurally wrong for detecting concurrent EMs; off-machine, `origin/work/{peer}/*` remains the only visibility — `git for-each-ref refs/remotes/origin/work/`. Same-machine: see fact #3 above.
- **Before authoring overlapping code fixes**, a concurrent-EM peer `git log` check on the target paths — a sibling may have already fixed it — **and verify the peer's landed change is *correct*, not merely present.** A shared-branch commit can be a landed *half*-fix (e.g. one that arg-wired an invocation but kept a buggy `grep|sed` extraction); bare commit-existence is not proof of correctness — read the peer's actual diff before building on the same seam. → [`daily-branch-discipline.md`](./daily-branch-discipline.md).
- **Recent peer commits on your exact plan surface = the peer may be running their OWN review pipeline — stand down before launching a parallel one.** When reconcile shows another session committed to the exact plan surface within the last ~15-30 min, treat it as a positive-liveness signal that the peer may be mid review+integrate. Do NOT launch a parallel code-review / integrator; grep the peer's `git log` for review/fix commits and check for an in-flight `state/review-trail/` sidecar first, then reconcile against their output and salvage only genuinely-unique findings. `cs_claim_plan` does NOT gate a peer's *inline* (same-session, uncommitted) work — the claim is no protection here (a live read only confirms existence).
- **Uncommitted edits on your plan's cited seams = a peer already executing the same plan.** The pickup collision check (`source_memo` / today-dated-plan) catches a duplicate *plan file*, but not a peer that picked up the same handoff, wrote the same plan, and is mid-execution with **uncommitted** C1/C2 edits in the shared tree. `cs_claim_plan` (gates `execute-plan` Phase 1.5 and `workstream-complete`) fails loud at the claim boundary when a second live session drives the same plan — but uncommitted work on the plan's cited seams is the earlier tell, visible before the full prior-art → reviewer → integrator pipeline burns the run getting to that gate.
- **Harvest a plan's deferrals against current disk, not just the spine flag.** A plan's `deferred: true` entry is a claim about the state at plan-write time. On a shared branch a concurrent peer can ship that exact deferral before you reach the harvest step — the flag is stale, the work is already on disk. Grep the deferred item's cited seam on `HEAD` before re-queuing or re-dispatching it; a deferral that already shipped is a duplicate-work risk, not a backlog entry.
- **Re-check `git log` before dispatching again, not just at pickup.** A pickup-time reconcile has a short shelf life on a busy shared branch — a peer can land commits on your exact surface in the interval between your pickup check and your next dispatch. Re-run the concurrent-work check immediately before dispatching, not only once at the top of the session.
- **A fresh execution handoff can trip its own stamp-commit pickup-liveness false-positive.** Picking up a handoff that was itself just stamped can register as a false "already in flight" signal against your own pickup. The engine-side fix (a lineage filter) is memo'd to the engine repo; the local workaround is to verify the positive is a true negative (no other session actually holds the claim) before proceeding, and proceed via named directives once verified rather than standing down on a false alarm.
- **Pickup updates the claim lock but not the handoff frontmatter's `claimed_by`.** WSC Step 0 Detector A resolves the predecessor handoff by frontmatter, so a claim taken via the lock without a matching frontmatter update is invisible to it — Detector A misses it and WSC falls through to Detector C, whose looser single-shared-directory-overlap match can land on the wrong predecessor entirely. Sanity-check `WSC_CONSUMED_HANDOFF` against what you actually picked up, and override the mis-resolved predecessor before Step 2.7/2.9 if Detector C's pick doesn't match.
- **Sanity-check Detector C before trusting a chain-terminal verdict.** A single shared-directory scope overlap is not ancestry — the CLI's own warning on a Detector C match says as much. Read that warning as a check to actually perform, not boilerplate: a chain-terminal disposition resting on one overlapping-directory match is exactly the false-predecessor shape this bullet and the one above both hit.

---
