# Concurrent-EM Hazards

**System:** coordinator
**Last Updated:** 2026-05-27 (created — bucket-A learn-lessons consolidation)
**Siblings:** [`scoped-safety-commits.md`](./scoped-safety-commits.md) (commit *content* — which files/hunks), [`daily-branch-discipline.md`](./daily-branch-discipline.md) (commit *location* — which branch), `coordinator/docs/wiki/cross-repo-communication.md` (cross-repo + same-repo session coordination).

---

## What this page is

The canonical narrative on the failure class that arises when **multiple EM (Claude Code) sessions share one working tree on one shared workstream branch**. The two sibling wikis own the *enforcement surfaces* (the commit helper, the branch hook). This page owns the *hazard catalog* — the symptom-indexed list of ways a shared tree bites you, the recovery procedures when it already has, and the read-side hygiene that keeps two sessions from clobbering each other.

This is one of the highest-recurrence lesson clusters in the system (≈40 distinct queue entries folded here). The recurrence is the evidence: these hazards re-fire faster than documentation reaches the EM at the moment of the `git` call. **Internalize the catalog; do not expect to look it up mid-incident.**

## The model — a shared bus, not a workspace

The active workstream branch is a **shared bus for every concurrent EM session on the machine**, plus the working tree and index those sessions all mutate. Three facts follow, and almost every hazard below is a corollary of one of them:

1. **The index is shared, last-writer-wins.** Anything you stage sits in the same index a sibling's `git add` / `git commit` / `--blanket` sweep can absorb. Staging is not a private act.
2. **The working tree is shared, last-writer-wins.** An uncommitted edit (` M`, `??`) you hold is overwritten the instant a sibling commits or checks out the same path. Holding an edit uncommitted is a bet that no sibling touches it first.
3. **A same-machine registry peer is addressable, narrowly.** Proven there only — never cross-machine, registry-absent, or a peer's internal state (`status` unverifiable; no trustworthy signal exists yet — see `coordinator/docs/wiki/cross-repo-communication.md` § sync-vs-async gate). Default coordination stays committed artifacts; a live peer is a verified exception. **Cite a peer by its `sessionId`; resolve the display name at the moment you send, never before.** The registry name is `nameSource: derived` — the harness mints it, neither repo owns it, it is unique in neither direction, and it is recycled to a later session once its holder exits. It addresses a process for as long as you hold it and identifies nobody afterwards (`docs/wiki/coordinator-tripwires/a-session-id-is-an-identity-not-an-address.md`).

Sibling commits, sibling dirty files, and a branch that advanced since you oriented are **normal**, not contamination. The discipline is to commit your own work narrowly and immediately, verify what actually landed, and never assume a clean tree.

---

## Hazard Catalog

Indexed by the symptom you'll actually see. Each entry: the trap, why it happens, the rule.

### H1 — `git add` absorbs a sibling's uncommitted edits (commit-content contamination)

**Symptom.** Your commit subject says one workstream; `git show --stat` lists files you never touched.

**Trap.** Any `git add` that names a *directory* (`git add tasks/ docs/`), an *untracked dir* (`git add -- <dir>` recurses into every file under it, including a sibling's 29K-line `diff.patch` or a 423MB sqlite blob), or a *whole shared file* a sibling also edited, stages content that isn't yours. `Edit`-replace-all followed by `git add -- <file>` is blanket-staging by another name — it stages every on-disk hunk, not just yours (one incident absorbed ~290 LOC of a sibling's probe additions). Path-scoped `git add` protects against *cross-file* contamination but not *cross-hunk* contamination within a contested file.

**Rule.**

- Never `git add -A` / `git add .` / `git add <dir>` on a shared branch (~/.claude/CLAUDE.md § Concurrent-EM Git Operations).
- Stage explicit files: `git add -- <file1> <file2>`.
- For a file a sibling also holds dirty, stage by hunk: `git add -p -- <file>` ([`scoped-safety-commits.md`](./scoped-safety-commits.md)).
- **`git diff --cached --name-only` before every commit** — read the FULL staged set, not your mental model of it. This single check pre-empts H1, H2, and H10. It is load-bearing, not ceremony.

**Why this is a PreToolUse block, not just prose.** The 2026-06-15 incident that hardened this rule had the doctrine already documented in ≥10 surfaces (CLAUDE.md, agent prompts, skills, wikis) and it was still bypassed at the action seam in 4 distinct concurrent-EM sessions in one day. Prose alone does not survive contact with the command-construction moment; `block-blanket-git-add.sh` (BLOCK-BLANKET-GIT-ADD) enforces it at the Bash-PreToolUse layer instead, with an env-var override only — never an inline prefix — pairing with a default-on EM-only gate in `coordinator-safe-commit`. This sets the general policy for the enforcement layer: an unambiguous command-class block with zero documented legitimate use outside the override ships **deny-from-day-one**; the Phase-5 soak gate () is reserved for *scope-membership*-class blocks, the kind  carves out ([`scoped-safety-commits.md`](./scoped-safety-commits.md)), where a command can be legitimate depending on what it touches. `git add -A`/`-dir` is the former kind, not the latter.

**The general principle this generalizes to: a subagent cannot see the global blast radius of an irreversible action on a shared tree, so the whole destructive class — history rewrite, `rm -rf`/`git clean -fdx`, destructive data/infra ops — is EM-locked, never subagent-reachable.** The lock only holds if its override escape hatch is withheld from subagent context: key the override on *who is calling*, never on env-var presence, or an eager subagent just exports the override itself and the lock is theater. An EM verifying the final state of a fan-out must grep each agent's actual change plus the full diff — never trust an individual agent's self-report, since agents dispatched in parallel race each other and each one looks locally correct.

### H2 — A "no stray staged" check that prints but doesn't halt is theater

**Symptom.** A pre-commit guard echoes the offending foreign path, then the commit runs anyway and re-attributes the sibling's work.

**Trap.** The `grep … || echo "stray!"` shape detects but does not gate. Under concurrent EMs a detect-without-halt check is worse than none — it produces a false sense of safety and a contaminated commit. H2 applies to any *non-blanket* commit guard that detects foreign paths but proceeds anyway.

**Rule.** Gate the commit on the check's exit code (non-zero → unstage with `git rm --cached -- <foreign>` or abort), or stage by explicit file list so the stray never enters the index.

**`git rm --cached` on a tracked path stages its ignore rule in the same commit.** This clone's
`pre-commit` guard refuses a commit deleting a path still in HEAD **and** on disk. A deliberate
untrack passes when the commit also stages the `.gitignore` rule that ignores the path, with no
unstaged edit to that `.gitignore`; a stale index never stages one. With no ignore rule, the path
is not being untracked: `git reset -- <path>`.

For `--blanket` sweep ceremonies, the blanket path subtracts live-sibling-claimed paths (Foreign set) before staging and unstages them via `git reset HEAD --`. → [`scoped-safety-commits.md`](./scoped-safety-commits.md) § "Carve-Outs and Why" for the blanket-path subtract mechanism.

### H3 — Commit without trailing `-- <pathspec>` is unsafe even after a clean scoped `git add`

**Symptom.** `git commit -m "..."` (no pathspec) lands a sibling's staged files under your subject; or returns *"no changes added to commit"* when you know you just staged work (a sibling commit swept the index between your `add` and `commit`).

**Trap.** Splitting `add` and `commit` across two Bash tool calls opens a window for a sibling's `git add -A` / `--blanket` to mutate the index. Path-scoped `git add` does not scope the *commit*.

**Rule.** Treat stage+commit as one atomic gesture, computed rather than hand-classified: call `ceremony.commit_v2` (engine repo, `coordinator_core/git/commit.py` :: `commit_paths`) with `paths` and `message` (no `repo` key: the op keys the repo from the calling worktree; an optional `repo_root` is a consistency assertion only) (and `deleted_paths` for anything being removed) — it builds the commit's tree from the paths you name rather than reading the shared index, so a peer's staged work cannot ride along and there is no horn to classify. No commit gate runs on this route, so verifying your own pathspec is the only check left. If a commit returns "no changes added," the work is likely in the reflog under a sibling's SHA — probe before retrying (see R4). Full mechanism + rationale in [`scoped-safety-commits.md`](./scoped-safety-commits.md) § "Atomic stage+commit gesture" and §.

**Same-invocation `add`+`commit` is not the protection — the trailing pathspec on `commit` is.** `git add -- <paths> && git commit -m "…"` with no pathspec on the `commit` half still takes the whole shared index, even though the `add` half looks scoped — atomicity of the two calls in one invocation was never the mechanism that protects you. Write the pathspec on `commit` every single time, with no exception for "I just added exactly these" or "it's all one command." When a mix of tracked and untracked files forces a `git add`, write the full pathspec twice: `git add -- $P && git commit -m "…" -- $P`. Tell: if the commit's file count exceeds the number of paths you named, stop and read `git show --stat` before doing anything else.

**The inbound mirror image: anything you stage is available for any peer's next pathspec-less `git commit` to claim.** H1 above covers you absorbing a sibling's uncommitted work; the reverse is just as live and far less intuitive. Content you stage and then leave staged while doing further work can be swept into a CONCURRENT session's plain `git commit`, landing under an unrelated subject line — and your own later commit then finds an empty index and silently no-ops. The content is correct on disk, but attribution and traceback are lost. If a commit reports nothing staged when you believe you staged something, do not read that as "already committed" — run `git log --oneline -3` and find whose commit took it. History-rewriting to un-mix afterwards is worse than the smear on a branch peers are still committing to; report it honestly instead.

**A directory pathspec on a shared-queue dir is pure downside, even when it feels obviously yours.** Lifecycle dirs (`state/memo-outbox/`, `state/handoffs/`, other queue dirs) are the worst offenders: a CLI can add and remove files there on other sessions' behalf between your own calls, so naming the directory in `git add`/`git commit` can contribute zero of your own files while still sweeping in a peer's deletion or addition under your subject. Enumerate files explicitly, even when there are several and the directory feels obviously "mine." The same trap reaches this directory-pathspec form even when it's authored ahead of time rather than typed at commit moment: a spinoff handoff's `scope:` frontmatter block, mechanically fed straight into `git add` by `spinoff-deliverable-and-commit`, absorbs every dirty file under a directory-wide entry (`docs/decisions/`, `state/goals/`) exactly the same way — including a concurrent session's in-flight work under that same directory. Write `scope:` blocks as specific file paths, or the narrowest directory the picking-up EM genuinely owns exclusively, never a shared directory by name.

**A directory pathspec on `git commit` reads working-tree state, bypassing the index — a deliberate `git restore --staged` hold-back does not survive it.** `git commit -- <dir-pathspec>` commits the *working-tree* contents of every matching file, not the index. A file you deliberately unstaged (`git restore --staged <file>`) to hold it back from the commit is still swept in if its parent directory is named in the commit pathspec — its unstaged working-tree edits still match the directory pathspec. To truly hold a file back from a directory-scoped commit, either commit by explicit per-file pathspec that excludes it, or set the file aside first (never a whole-tree stash — see H6/H7) — never rely on `restore --staged` alone once a directory is named on the commit.

**The bypass is not limited to directory pathspecs — a single-file pathspec does it too.** `git commit -- <file>` reads that file's current *working-tree* content, not what you staged. If you ran `git add -p -- <file>` to isolate your hunks from a sibling's interleaved edits (H1/R2), then commit with that file named on the pathspec, the partial-hunk stage you built is silently discarded and the whole on-disk file — your hunks plus whatever the sibling still has dirty in it — ships under your subject instead. Path-scoping the `commit` half protects against pulling in *other files* from the index; it does nothing to protect a hunk-selective stage of the *named* file. For a genuinely hunk-selective commit on a shared file, this primitive cannot do it — the working-tree read defeats it by design — and the temp-index recipe (H46) is the correct tool.

**A file-level commit mechanism's touch-list is a per-FILE boundary, and it un-does a per-HUNK split you already made.** If you isolated your hunks from a peer's in a contested file (H1's `git add -p` recipe, or a `git diff` → filter → `git apply --cached` split), a *later* commit mechanism that computes its scope per file — including a safety-net offer built from the session's touch-list — will see the file as legitimately yours (you did edit it) and commit the *working tree* version, silently re-absorbing the peer's hunks you had just separated out. Its own "excluded N files, 0 claimed by another session" report is true at file granularity and says nothing about hunk granularity, so it reads as reassuring while doing the opposite of what you'd expect. A hunk-level separation earned earlier in a session does not survive any later file-level commit mechanism touching the same path — re-verify with `git show --stat` after any such mechanism runs, and prefer committing the *index* rather than the worktree for a path you've hunk-split (H46's temp-index recipe, or a tool that detects and honors an index/worktree disagreement, if one is available).

**The add/commit-scoping distinction (§ [`scoped-safety-commits.md`](./scoped-safety-commits.md)) is usually cited as an add-time rule only, and that under-states what it governs.** Read narrowly, it sounds like it settles scoping the moment you `git add`; in practice add-scoping and commit-scoping are two independent decisions, and `git commit` without a pathspec commits the *whole index* — everything anyone has staged, not just what you `git add`ed — regardless of how carefully you scoped the add. A clean, narrowly-scoped `git add` is not evidence the following `git commit` is scoped; only a pathspec on the `commit` itself is.

### H4 — A sibling's workstream-complete / blanket sweep absorbs your in-flight edits

**Symptom.** Your uncommitted edits ship inside a sibling's commit; that commit's subject doesn't describe your work. Or your staged handoff `git mv` is reverted by the same sweep.

**Trap.** While you hold an edit uncommitted, a concurrent `/workstream-complete` or `--blanket` sweep stages and commits whatever is dirty in the tree — including your work. This is the inverse of H1 (you're the victim, not the polluter), and it is structurally undefendable from your side once the edit is dirty and unguarded.

**Partial prevention.** The `--blanket` path subtracts live-sibling-claimed paths before staging: paths tracked in your session's `touched.txt` are excluded (unstaged via `git reset HEAD --`) and left in your tree. This means *tracked* in-flight edits are protected from blanket absorption. **Untracked edits (files you modified via Bash, files you haven't yet touched via Edit/Write, or new files not yet `git add`ed) remain at risk** — the mtime-based heuristic may not have recorded them in your `touched.txt`, so they won't appear in the sibling's Foreign exclusion set. The rule below is still the primary defence. (Setting `COORDINATOR_BLANKET_ACCEPT_FOREIGN=1` skips the subtract — see scoped-safety-commits.md § Carve-Outs and Why for when this is legitimate.) → [`scoped-safety-commits.md`](./scoped-safety-commits.md) § "Carve-Outs and Why" for the subtract mechanism; § "Stage Bug-Sweep Fix Edits" for the symmetric treatment.

**Rule.** **Commit shared / hot files explicitly and regularly, on your own authority — never batch them for workstream-complete, and never ask permission to commit.** For known shared buses (`state/lessons/`, `state/improvement-queue/`, shared registration/index files), `git add -- <file> && git commit -m "..." -- <file>` at the next coherent boundary after the edit (agree-case form — see H3's disagree-case caveat if you staged a partial hunk). The window between edit and commit is the attack surface; keep it short.

**A commit is a savepoint for a discrete chunk of work** — something worth logging, safeguarding, tracking, and unwinding atomically if it turns out wrong. That definition sets the cadence: commit when you have such a chunk, which on a hot shared file is usually within a minute or two of the edit anyway. It is not a per-edit trigger. A commit per `Edit` call is its own defect — it destroys the atomic-revert property (the chunk is now scattered across N commits) and every one of those commits takes `.git/index.lock`, turning one session into a lock-contention source for every peer on the tree (H31).

**"Commit often" and "don't ask to commit" are two rules, and only the second is absolute.** Committing is EM remit — never a permission question, never a thing to surface. Cadence is a judgment call the EM owns and should make thoughtfully; the wrong answers are holding everything for workstream-complete and firing a commit per keystroke, and there is a wide correct range between them.

### H5 — Committing a shared registration/index file ships a HEAD that imports untracked modules

**Symptom.** `git add -- __init__.py` (the hookimpl list, plugin registry, module index) sweeps in concurrent sessions' uncommitted registrations whose target modules are still `??` untracked. HEAD now imports modules absent from git — a latent broken-clean-install, masked on the author's disk and (if the loader graceful-fails on ImportError) silently non-registering on a clean checkout.

**Trap.** This is H1 specialized to registration files, with a second-order failure: the absorbed edits introduce `import` statements whose targets you never committed.

**Rule.** Before committing any shared registration/index/`__init__` file under concurrent EMs:

1. `git diff --cached --name-only` — see the full absorbed set (H1 baseline).
2. For every new `import` / `from … import` the commit introduces, confirm the target module is `git ls-files`-tracked. An import of an untracked sibling module is a HEAD-break, not a harmless extra.

If you find absorbed registrations, the fix-forward is to commit the referenced impls+tests too (if complete and green on disk), turning the latent break into a real landing — not to revert the registration. (project-rag-ue-addon tc-34: a commit imported four nonexistent-in-git chunker modules this way.) → cross-link: [`scoped-safety-commits.md`](./scoped-safety-commits.md) H1 staging rules.

### H6 — Blind `git stash pop` reverts committed fixes (the stale-stash trap)

**Symptom.** A crash-day, pickup, or concurrent-session stash looks like unsaved work; popping it reverts fixes that already shipped as committed work.

**Trap.** A stash diff is relative to the stash's *parent*, not HEAD. After HEAD advances (the session continued and committed equivalents through normal flow, or a sibling committed them), the stash's "additions" become *reversions*. The stashed content can be the same bytes as what was committed — but relative to HEAD, applying the stash undoes the commit. A blind pop silently rolls back later commits.

**Rule.** Before popping any stash older than the branch tip, diff each stashed blob against HEAD per file:

```bash
git rev-parse stash@{0}:<f>   # vs  git rev-parse HEAD:<f>   → SAME = redundant, skip
git diff HEAD:<f> stash@{0}:<f>   # on the differs: a hunk that REVERTS a later commit = stale
```

Rescue only genuinely-unique content (e.g. an uncommitted lesson), then `git stash drop` — never blind-pop. (project-rag: `stash@{0}` base would have reverted an OOM prereq, a paths-lint routing fix, and an ndcg dedup.) Pairs with CLAUDE.md "Probe edits in git stash push -u / pop." Distinct from H7 (wrong-owner stash trap).

**Never wrap a long-running command inside a `git stash push ... pop` bracket.** A full test-tier run (or any multi-minute command) run inside the bracket can hit the Bash tool's own timeout and get killed mid-bracket, leaving the change stashed and un-popped — indistinguishable on the tree from H41's accumulating pile until someone finds it. Scope the stashed baseline comparison to fast, targeted files (seconds, not minutes) so the whole bracket completes inside one tool call, or skip the stash entirely per H6/H7's "ask can I answer this without touching the tree" guidance — and always verify the pop actually landed (`git stash list` empty, working tree matches expectation) rather than assuming the bracket ran to completion.

### H7 — Bare `git stash pop` pops a *sibling's* stash (the wrong-owner trap)

**Symptom.** A bare `git stash pop` dumps unrelated content + merge conflicts (e.g. a `DU` on a 423MB `chroma.sqlite3`, a `UU` on `.workday-start-marker`) into your tree.

**Trap.** `stash@{0}` is a single global ref shared across all sessions in the tree — it is NOT scoped to your session. Worse: `git stash push -- <path>` that prints *"No local changes to save"* is a **NO-OP** (often because a sibling already *committed* your edit), so your subsequent bare `pop` reaches past empty and pops the sibling's `stash@{0}`.

**Rule.**

- Before relying on a stash to isolate a change, confirm it's an uncommitted working-tree delta: `git --no-optional-locks status --short <path>` non-empty. Under concurrent EMs your edit may already be committed, making the push a no-op. (A manual-read `git status`/`git diff` takes `.git/index.lock` and contributes to fleet-wide lock contention; `--no-optional-locks` avoids it and must sit between `git` and the subcommand — `git status --no-optional-locks` hard-fails. `git diff --cached` and `git ls-files -m` don't need the flag. This flag belongs on a genuine recovery/forensic read like this one — a step that only fires once you're already isolating a specific stash. A routine "before every commit" git-read mandate doesn't earn the flag; it gets cut outright, because a diligent EM reads the tree without being told to.)
- **NEVER `git stash pop` without `git stash list` confirming `stash@{0}` is yours** (branch + subject match). Always stash with a message: `git stash push -u -m "<subject>"`.
- For "does my additive change cause failure X?" — reason it out. A purely-additive change (new module + one registration) cannot affect unrelated tests; don't stash-dance on a shared tree to find out.
- Recovery if you popped a sibling's stash: `git stash show --name-status stash@{0}` to scope, restore only those paths (`git rm --cached` for not-in-HEAD workspace artifacts, `git checkout HEAD -- <f>` for tracked), leave the stash for its owner.

**If a whole-tree stash happens anyway, snapshot before any pop attempt.** The safer default is never to reach for a stash at all — the question a stash is usually reached for ("is this failure pre-existing, or did my change cause it?") is often answerable by reading which files the failing check actually opens, not by mutating the shared tree; ask "can I answer this without touching the tree?" first. But if a whole-tree stash has already landed (yours or a sibling's), immediately snapshot `git stash show -p` to scratchpad before any pop attempt — that snapshot is the only lossless recovery path if the pop then collides with a sibling's re-applied work.

**A whole-tree `git stash` on a shared branch destroys peer sessions' uncommitted work — this is not a rare edge case but a recurring, severe destruction event, and it can be reached for even when doctrine already tells the agent not to.** Recovery once it has already fired is by diff shape, not blind reasoning: classify each stashed path by comparing `stash@{0}:<f>` against both HEAD and the on-disk file — a path where the stash content matches HEAD is redundant and safe to drop; a path where the stash content diverges from HEAD **and** the working tree already holds a different, further-advanced version is a peer's superseded WIP (restore nothing, just drop); a path with no HEAD/working-tree counterpart at all is the only case where the stash is the sole surviving copy and must be recovered before anything is dropped. Do this per-path before any `stash drop` — never drop the whole stash on the strength of one path's classification.

**Red-proofing agents (making a red check green, or reverting a broken fix) reach for `git stash` by default, and an unscoped stash on a shared tree eats every peer's uncommitted work invisibly** — a single sweep of this repo found 15 abandoned stashes, several holding sibling agents' work with no owner signal anywhere on the tree (nothing currently surfaces a stash you did not create). The available-and-mutation-free alternative for the actual question a red-proofing agent is usually asking ("what did this look like before my change / before the last known-good state?") is to copy the file to scratchpad or read it via `git show <ref>:<path>` — both inspect without touching the shared index or working tree, and neither can collide with a peer's parked work the way a stash can.

**`git stash push -- <own paths>` is not automatically the safe scoped alternative it looks like.** A scoped push dies entirely — creating no stash at all — if any named pathspec is untracked (`error: pathspec '…' did not match any file(s) known to git` — needs `-u`), and the output reads like a partial success while the tracked paths you did name are left untouched. The reflexive `git stash pop` that follows then pops `stash@{0}` — which under that failure mode is a PEER's stash, not an empty one. Before any pop, check the top entry's base commit in `git stash list` (`WIP on <branch>: <sha> <subject>`); if that sha is not your current HEAD, the stash is not yours.

**GitHub Desktop stashes the whole tree by itself, no agent involved**, sweeping every session's uncommitted work at once. The harness surfaces the resulting missing files as an innocuous "file was modified, either by the user or by a linter" note rather than naming a stash — do not trust that note; check disk. The tell is a `!!GitHub_Desktop<<branch>>` entry in `git stash list`. Recover with `git checkout stash@{0} -- <only your paths>`, never `pop` — a GitHub Desktop stash holds several sessions' work at once, and popping it dumps all of it into your tree.

**Subagents reach for `git stash` unprompted, and the EM-lock does not block it.** A dispatched executor can stash mid-sync to get a clean baseline and then die on a quota limit with its work parked in the stash and the on-disk files reverted. Put an explicit "no git stash — the tree is shared with live sessions" line in every executor/integrator dispatch brief, and on any agent death, check `git stash list` for an orphaned entry before assuming the work is simply lost.

### H8 — `--amend` / `rebase` / `checkout --detach` collide with concurrent work

**Symptom.** A history-rewriting op on a shared dirty-tree branch aborts (dirty tree), reverts a sibling's tracked files, or collides with a concurrent amend.

**Trap.** `git rebase` aborts on a dirty tree; `checkout --detach` reverts tracked files; `--amend` races a sibling amend. All three touch the working tree or index a sibling is using.

**An armed auto-push hook is a fourth, independent way `--amend` collides, and it fires even with no sibling in sight.** A pre-amend check that feels sufficient — "is HEAD still the commit I just made?" — only rules out a *peer* having committed on top; it says nothing about whether the commit has already been *published*, and on a branch with an auto-push post-commit hook it usually has, within seconds. Amending a published commit makes local history diverge from the remote (non-fast-forward), and every subsequent auto-push then fails silently into `.git/push-failures.log`, with crash-insurance off until someone notices. Before amending, check `git rev-list origin/<branch>..HEAD` (or `git fetch && git --no-optional-locks status`) to confirm the commit is unpushed — local HEAD alone does not answer this. If it is already on the remote, do not amend and do not force-push (a peer may hold it); land a follow-up commit instead, or if the amend already happened, `git merge origin/<branch>` to reconcile — content-free and safe when the amend only changed the commit message. Better still, get the commit subject right the first time: a frontmatter-mutation guard that fires *after* the commit is often what prompts the amend in the first place, and satisfying it pre-emptively avoids the whole trap.

**Rule.**

- **Prefer new commits over `--amend` on a shared bus.** Quick-saves are cheap; rewriting shared history is not.
- To **reword a commit buried under concurrent commits** on a shared dirty-tree branch, use pure plumbing — never `rebase`/`checkout`:
  1. Rebuild the target: `git commit-tree <tree> -p <parent> -F msg` (reuse each child's exact `^{tree}`, rewritten parents, preserved author/committer ident+date).
  2. Replay children reusing their trees.
  3. **GATE on `final^{tree} == old_tip^{tree}`** before swinging the ref.
  4. `git push --force-with-lease=<branch>:<old-origin-sha>` so a racing push aborts safely.
  5. Abort if any commit in range is a merge (single-parent reuse is unsafe).

  Plumbing never touches the working tree or index, so the sibling's WIP is safe. → also in [`daily-branch-discipline.md`](./daily-branch-discipline.md).

**Recovery when `--amend` has already clobbered a peer's commit, while unpushed.** `git reset --soft <peer-sha>` restores the peer's commit byte-identically AND returns any staged files it carried to the index exactly as they left them — verify with `git diff <peer-sha> HEAD` returning empty. Then check `git branch -r --contains <clobbered-sha>`: if the bad SHA never reached a remote, the damage never left your machine and no cross-session notification is owed. If it *has* been pushed, do not force-push to "fix" it (H8's rule above already covers that) — the mis-attribution is the cheaper cost to eat.

**An amend's damage is not only the message — it can silently move a commit's provenance downstream.** A mis-aimed amend that only changes a peer's commit message still restamps authorship; a close-ceremony's review-scale measurement (H37, H53) that lists owned commits by author or sid can then credit the amending session with a commit it never wrote, corrupting the record a second time in a way nobody thinks to check.

**A "safer" no-pathspec recovery for `--amend` fallout can itself repeat the mistake it's fixing.** One incident's own corrective lesson was written as "use `git apply --cached` → `git commit` with no pathspec" for a hunk-selective recovery — and within the hour, the session that wrote it followed exactly that shape and swept 13 files belonging to a different peer into the recovery commit. `git commit` with no pathspec is *itself* a member of the "resolves its own scope at execution time" class this whole hazard is about (alongside `--amend` resolving against current HEAD and a directory pathspec resolving against current working tree) — a staged-only commit assumes the index stays yours between `add` and `commit`, which is exactly what a shared index does not guarantee. The corrected shape: a pathspec commit is scope-explicit and is the default; genuine hunk-selective staging that cannot take a pathspec must isolate itself with a private `GIT_INDEX_FILE` (H46's temp-index recipe) rather than sharing the repo's index. Verify scope AFTER committing (`git show --stat`), not only before — most of these incidents were only visible in the post-commit stat.

### H9 — `git mv` / rename hazards on a shared branch

**Symptom.** A staged forward-rename survives a worktree-looks-correct revert; or a rename commit lands without its content edit; or a rename leaves an orphaned staged deletion.

**Trap.** Three distinct rename traps:

- A `git mv` revert does NOT undo a staged forward-rename — `find`/worktree appearing correct ≠ index clean. `git ls-tree HEAD` is authoritative.
- `git mv src dst` then `Edit dst` then `git commit -- dst` lands the rename without the content change (the staged rename is content-identical to src). Correct order: `git mv` → `Edit dst` → `git add -- dst` → `git commit -- dst`.
- `git mv A B && git commit -- B` leaves A's staged deletion orphaned. Pathspec must enumerate both sides: `git commit -- A B`.

**Rule.** On a shared branch, fuse a directory-rehome (`git mv` + edits + `git add` + `git commit`) into **one Bash call** — separate-call windows let a concurrent session revert between steps. Enumerate both rename sides in the commit pathspec. Detailed treatment in [`scoped-safety-commits.md`](./scoped-safety-commits.md) §§ "`git mv` + Edit ordering" and "Rename pathspec must include both sides".

### H10 — Path-filtered `git status` lies; verify what actually landed

**Symptom.** `git status -- <your-paths>` shows a clean expected scope, but the commit carried foreign files.

**Trap.** A path filter hides exactly the foreign files the index actually carries. Under concurrency the filter is a blindfold.

**Rule.** Bracket every commit on a shared branch with unfiltered audits:

- **Before:** `git diff --cached --name-only` (full staged set).
- **After:** `git show --stat HEAD` (confirm the file list matches intent).
- **After high-concurrency fan-out (N>5):** `git log -p --since="<dispatch-start>"` audit before merge — look for diffs exceeding their subject's scope and ghost commits with no clear attribution.
- **Verify your commit landed with `git log -N | grep <subject>`, never `git log -1`.** On a shared branch, `git log -1` may show a sibling's commit; grep recent log for your own subject line to confirm your commit actually landed.

### H11 — `git checkout --ours` and mtime pitfalls

**Symptom.** Downstream mtime-based pre-flights misfire after a conflict resolution; or conflict markers persist after `--ours`.

**Trap.**

- `git checkout --ours <path>` updates the worktree mtime even when content matches HEAD — mtime-based detectors (the commit-helper's mtime fallback included) then misclassify the file as freshly-edited.
- `git checkout --ours <path>` resolves the `AA` index stage but does NOT refresh the worktree from stage 2 — conflict markers can persist in the file.

**Rule.** After `git checkout --ours <path>`, follow with `git checkout HEAD -- <path>` and **verify the file content** (grep for conflict markers `<<<<<<<`) before staging. Be aware mtime-based scope tooling may misfire on `--ours`-touched files; prefer explicit `git add -- <path>` over mtime fallback in conflict-recovery flows.

### H12 — Sibling-session coordination is via committed memo, never their dirty file

**Symptom.** A fix needs a 2-line change in a file a sibling holds dirty (` M`). Editing it or `git commit -- <file>` sweeps the sibling's uncommitted work (H4). `SendMessage` doesn't reach them.

**Trap.** Touching a sibling's dirty file is the H1/H4 collision either way — a live read confirms existence, not that they'll commit on request.

**A drafted cross-repo memo is not a sent one, and the CLI's returned path does not say which.** The `cross-repo-memo` CLI has a draft → send lifecycle: `draft` stages the file in the *sender's own* `state/memo-outbox/` and prints that local path; only `send` validates frontmatter, writes into the receiver's `cross-repo/inbox/`, and prints a line labelled `Receiver-side:`. Reporting a printed path as delivered without checking which step produced it reports an outbox path no recipient can read — the failure is silent because the file exists, is committed, and reads as a deliverable. The discriminator is not "did a memo file get written" but "did the CLI print `Receiver-side:` for it"; a path containing the *sender's own* repo name has not been sent. This generalizes to any stage-then-publish tool whose staging step itself returns a plausible path — a draft PR, a queued notification, a stashed commit: the returned path proves staging, never delivery.

**Rule.** **Split at the concurrency seam.** Commit the clean part of your fix; write a dated `archive/YYYY-MM-DD-<topic>.md` memo. Also: a `claimed` status or an `in_flight` handoff stamp is a collision signal — grep the shared branch (`consumed_by`/`claimed_by`) before building on a handoff that shows this status. with the exact atomic change + file links; leave their dirty file untouched. The receiving session reads the memo and lands it. Distinct from a cross-repo memo (different repo) and from Agent Teams `SendMessage` (same team context). → `coordinator/docs/wiki/cross-repo-communication.md` § same-repo concurrent sessions. If you discover >100 LOC of unstaged changes in a shared file you didn't edit, check the registry first, else treat it as activity — edit unrelated files only, resume after they commit ([`scoped-safety-commits.md`](./scoped-safety-commits.md) § "Large unstaged diff in shared files").

### H13 — Scope process-kills to your own invocation, not the runtime class

**Symptom.** Killing "all pytest processes" (or any runtime-class kill) catches a concurrent EM's unrelated run, the embed sidecar, or the MCP daemon.

**Trap.** The Python/pytest/node runtime is shared across concurrent sessions and long-lived services. A class-level `Stop-Process -Name python` / `pkill -f pytest` is indiscriminate.

**Rule.** Match on the specific command line (your test paths/flags) before killing — `Win32_Process.CommandLine` filtering on Windows, `pgrep -f "<your-exact-args>"` on POSIX. Never blanket-kill a runtime shared with concurrent sessions or daemons.

### H14 — Concurrent `/workweek-complete` or `filter-repo` flips/resets your tree

**Symptom.** A concurrent `/workweek-complete` flips the working tree to `main` mid-session, landing your commits on `main`. A concurrent `git filter-repo` resets working-tree state across all sibling sessions.

**Trap.** These are tree-global operations a sibling can run while you're mid-flight; they're not scoped to one session.

**Rule.** **Commit narrative drafts and WIP BEFORE any review/merge/history-rewrite ceremony you know a sibling might run.** After such a ceremony, verify your branch is still your branch (`git branch --show-current`) and your commits didn't land on `main` (`check-shipped-on-main.py` / `git log main`). If your commits landed on `main` via a sibling's flip, surface to PM — do not improvise a fix on `main` (read-only-main doctrine).

---

## Recovery Procedures

When a hazard already fired. **Disk and reflog are authoritative; chat and your memory of what you staged are not.**

### R1 — Abandoned `git stash pop` (UU/DU/UD stages, no MERGE_HEAD)

Diagnosis: index shows `UU`/`DU`/`UD` stages but there is no `MERGE_HEAD` → an abandoned `git stash pop`, not a merge. Recovery requires **stage-by-stage decisions, not auto-commit**:

- `git stash show --name-status stash@{0}` to scope what the pop tried to apply.
- Per path: `git checkout HEAD -- <tracked>` to discard the stash's version, or `git rm --cached <not-in-HEAD-artifact>` for workspace junk.
- Verify no conflict markers remain before staging anything.
- Do NOT `git commit` your way out — you'll bake the half-applied stash into history.

### R2 — Staging one hunk from a concurrent-EM-entangled file

Content-verify the extracted patch before committing: grep for your own marker AND assert the peer's content is absent. Then a broad bleed-grep across the staged set before commit. `git add -p -- <file>` is the staging primitive (H1).

### R3 — Phantom test failures from a sibling's uncommitted working-tree diffs

Before classifying a failure's scope, a 30-second verification: `git stash push -u -m "phantom-check"` your local changes, re-run, `git stash pop`. If the failure vanishes with your changes stashed, it's a sibling's dirty-tree artifact, not your regression. (Confirm `stash@{0}` is yours per H7.)

### R4 — "no changes added to commit" / swept index — reflog probe

```bash
git reflog --date=iso | head -20    # find the foreign commit's parent
git stash list                      # check for auto-stashed state
git fsck --lost-found               # last-resort dangling-blob recovery
git show --stat <foreign-sha>       # did a sibling commit absorb your files?
```

Identify the sibling commit; if it absorbed your files they're now in HEAD under the wrong subject — resolution (cherry-pick / reword via H8 plumbing / revert+redo) is a PM call. Do NOT blindly retry `add && commit` — that repeats the race. Full sequence in [`scoped-safety-commits.md`](./scoped-safety-commits.md) § "no changes added to commit".

---

## Detecting Concurrent Work at Pickup / Plan-Time

-> Relocated to [`concurrency-safety-patterns.md`](concurrency-safety-patterns.md).

## Cross-platform / tooling gotchas under concurrency

- **CRLF `autocrlf` silently drops files from commits** despite `git add` succeeding (Windows). Verify staged-count vs committed-count post-commit. → `claude-code-platform-gotchas.md`.
- **Cross-shell line-count comparison is NOT a drift oracle.** `wc -l` (Git-Bash) and `Measure-Object -Line` (PowerShell) disagree on the *same* file because of CRLF and final-newline handling — bash counts `\n` terminators, PowerShell counts lines including a non-terminated last line. A line-count delta between two shells is a measurement artifact, not evidence a sibling edited the file. **Use `git --no-optional-locks status` + `git log -- <file>` as the only drift oracle, and stay in ONE shell for any given measurement.** → composes with H10 (path-filtered `git status` lies) — both are "the measurement you reached for is lying about concurrent state."
- **Multi-line commit messages via the Bash tool** must use a heredoc or `git commit -F <file>`, not PowerShell `@'…'@` here-string syntax — the here-string leaks a stray `@` into the subject. → `claude-code-platform-gotchas.md`.
- **Pre-commit hooks must stream large staged diffs** (`mktemp` + `grep`), not capture `git diff --cached` into a bash variable — multi-hundred-MB staged-deletion diffs OOM the shell. → `coordinator/docs/wiki/coordinator-tripwires/` hook-authoring.
- **GitHub force-merge requires bypassing BOTH rulesets AND classic branch protection** — they are independent gates.

---

### H15 — Concurrent `/update-docs` silently pre-populates archive and orientation entries

**Symptom.** You reach `/workstream-complete` to write an archive entry or update the orientation cache, only to find the entries are already there — or worse, you write a duplicate.

**Trap.** A sibling session running `/update-docs` while you were working may have swept your commit hashes into `archive/completed/`, the orientation cache, and the project tracker. Nothing prompts them to tell you; the surfaces look clean until you diff.

**Rule.** Before adding any archive/orientation entry at workstream-complete, grep `archive/completed/` for your commit hashes and check the orientation cache's `git_head_at_generation` field. If your work is already indexed, skip the entry — do not add a duplicate. Duplicates cause merge friction and wasted edits on shared branches.

### H16 — Shared-file edits under concurrent EMs get clobbered at workstream-complete

**Symptom.** Edits to `state/lessons/` or `state/improvement-queue/` accumulated during a session vanish when a concurrent session commits its own version before your workstream-complete commit.

**Trap.** `state/lessons/` and similar shared buses are last-writer-wins on the working tree. A staged `git mv` or pending edit held for the batched workstream-complete commit is overwritten the moment a sibling's commit/checkout touches the same path (H4). Two lessons appended mid-session can be silently lost.

**Rule.** When editing a known shared file during a multi-session window, commit it at the next coherent boundary — `git add -- <file> && git commit -m "..." -- <file>` (agree-case form — see H3's disagree-case caveat if you staged a partial hunk) — rather than holding it for the batched workstream-complete commit. Regular, unasked, narrow commits; the unit is a discrete revertible chunk, not an edit (H4 § "A commit is a savepoint").

### H17 — Line-number-keyed allow-lists drift silently under concurrent editing

**Symptom.** A `file:line`-keyed exemption registry (e.g., a spawn-audit allow-list) suddenly shows false violations after a session's edits shift line numbers.

**Trap.** Any registry keyed by line number is O(edits) fragile and breakage is invisible until the gate runs. On a shared concurrent-EM branch, multiple sessions' edits compound the drift across sessions. Prior "Line drifted" triage comments in such files are evidence of this failure pattern repeating.

**Rule.** Reconcile via the test's own collectors (e.g., `_collect_hits` + stale-key diff), not truncated pytest output. Longer-term, such registries should key on a stable marker (function signature, symbol name), not line number. When taking over a `file:line`-keyed registry, treat any pre-existing drift comments as a structural warning — the registry design will fail again.

### H18 — Workstream-complete housekeeping artifacts are exposed to concurrent tree resets

**Symptom.** Mid-`/workstream-complete`, a concurrent crash-recovery session runs a working-tree reset that wipes this session's uncommitted lessons, plan edits, orientation updates, and untracked completion-log entries.

**Trap.** The branch is a shared bus; other sessions run destructive git ops (checkout, clean) without coordination. Committed work survives; uncommitted working-tree state has no protection.

**Rule.** During `/workstream-complete`, commit housekeeping artifacts as they become coherent rather than batching all edits then committing once at the end. Untracked deliverables (completion entries, review trail JSON) are especially exposed to `git clean` by a sibling's crash recovery. Workstream-complete is not the moment to accumulate — it is the moment to commit narrow and unasked. Group the artifacts that belong together into one commit; a commit per file here buys nothing and costs lock cycles (H4 § "A commit is a savepoint"). **Structural enforcement:** the commit-narrow-and-unasked rule is backed by the engine repo's `coordinator_core.bash_guards.dispatch_checks.check_destructive_git_clean` (BLOCK-DESTRUCTIVE-GIT-CLEAN), a PreToolUse guard that DENIES a `git clean` which would remove untracked load-bearing deliverables — see `coordinator/docs/wiki/coordinator-tripwires/`.

### H19 — A just-authored plan's cited seam can drift mid-execution when a concurrent session refactors shared infra

**Symptom.** An executor finds the function, file, or call-site it was directed to modify has moved — extracted into a shared lib or renamed — between plan-write and execution.

**Trap.** The plan-substrate-staleness rule ("survey before dispatching") has a concurrent-session corollary: even same-session-authored plans can drift when a sibling EM refactors shared infra in parallel. The plan's seam was accurate at write time; the disk is different at execution time.

**Rule.** When an executor finds its cited seam has moved into shared/out-of-scope territory, the correct response is an in-scope adaptation that preserves behaviour — NOT silently widening scope to absorb the drift (Branch D violation). Flag the deviation in the return so the EM records it. If the seam moved into a shared library that is genuinely out-of-scope, compute the new field or behaviour via an inline alternative, deliver identical observable behaviour, and report the deviation explicitly.

**Drift also strikes a spec amended mid-execution, not only a seam a peer moved.** Executor briefs freeze at dispatch/emit time; a decision record or plan amended after that point has no path into code a brief already produced, and — easier to miss — no contact with the real payload it's being amended to describe. One decision record was amended three times during its own plan's execution: on the code side, every amendment missed the already-frozen executor brief and was caught only by the EM re-running tests, never by the executor or a type checker; on the spec side, an amendment ratified a general fallback mechanism against a *hypothesized* payload shape ("all rows carry zero QIDs") that didn't match what actually shipped (8 of 9 pinned), building and testing machinery to serve one inert case. When a spec must be amended mid-execution, re-verify it against the actual current payload, not the assumption the plan was drafted under — and re-issue the executor brief rather than trusting an amendment to reach code that already exists.

### H20 — Editing Build-Input Source During an In-Flight Long-Running Build

**Symptom.** A source file edit lands mid-build; the build picks up partial state (some translation units see the new code, some see the old), producing a build artifact that is neither the pre-edit nor the post-edit executable — silent correctness corruption that passes compilation.

**Trap.** On a shared concurrent-EM tree, a long-running build (UBT, Cmake, tsc `--watch`, gradle) reads source files incrementally. An edit to a header or a widely-included module that lands mid-build is incorporated into only the translation units compiled after the edit — the earlier units already compiled against the old version. The resulting artifact is a chimera.

**Rule.** Before editing a file that is a build input on a shared tree — especially widely-included headers, generated files, or source files in an active hot-loop — check for an in-flight long-running build: `ps aux | grep -E "(UBT|cmake|tsc|gradle)"` (or equivalent). If one is running, either wait for it to finish and re-trigger, or make the edit and force a full rebuild. A partial-input build is worse than a clean rebuild: it produces an artifact that looks healthy but is not.

### H21 — Orphaned `.git/index.lock` survives commits under concurrent-EM (Git-for-Windows)

-> Relocated to [`tracked-machine-local-corruption-incident.md`](tracked-machine-local-corruption-incident.md).

### H24 — Concurrent sweep deletes uncommitted executor output between DONE and EM-commit

**Symptom.** An executor replies `DONE` citing files it wrote and tested (`.pyc` cached in `__pycache__/`), but when the EM runs `git status` to commit, the source files are missing from disk — and `git log --all --diff-filter=D -- <path>` returns nothing (they never entered git).

**Trap.** The EM-serial-commit-after-wave doctrine has a vulnerable window between executor `DONE` and EM commit. New uncommitted files are dirty-tree state with no git protection; a concurrent EM running a registry/age-driven sweep (the engine repo's `coordinator/bin/cruft-sweep`, test-tree cleanup, `/distill`) can classify them as old scratch and delete them. Disk-write + local test-pass + `DONE` is not durability — the bytes can vanish before they're committed.

**A resumed background Workflow has the same shape without a peer involved.** When a backgrounded Workflow dies mid-run (e.g. a session-limit hit) and is resumed via `resumeFromRunId`, agents that had already errored may have written partial files to the shared tree *before* failing — the resume replays completed agents from cache and re-runs only the errored ones, but the truncated result payload from the dead run is not proof the tree is clean. Check on-disk state for partial artifacts (a chunk that wrote code but not its test) before and after resuming, rather than trusting the payload.

**Rule.** Two-leg fix. **Recovery shape:** when an executor's `DONE` cites a file the EM can't find on disk, issue a *recovery dispatch with a commit-on-write override* — the brief explicitly lifts the no-commit rule for this single chunk and instructs the executor to `git add -- <path> && git commit -m "..." -- <path>` immediately after Write+verify (agree-case form; see H3's disagree-case caveat). Note "files swept" in the prompt so the executor doesn't try to recover from a phantom prior state. Do NOT re-dispatch the original brief blind. **Long-fix:** shorten the EM-side commit cadence on heavily-concurrent days — commit executor output as `DONE`s arrive, not after the whole wave. An executor's returned file set is the natural unit: one commit per `DONE`, not one per file it touched, and not one for the wave.

### H25 — Concurrent sibling `git stash push -u` absorbs in-flight executor edits across the fan-out

**Symptom.** Mid-fan-out (N parallel write-capable executors), a sibling session runs `git stash push -u` to clear their tree for a probe. The working tree empties atomically; executors that continued writing after the stash see disjointed state. Executors that completed after the stash report `DONE` truthfully against the live tree at edit time but their pre-stash edits are gone. Post-stash audit shows ~70% file-landing rate against the report.

**Trap.** `git stash push -u` is destructive to the working tree, not coordinative — there is no per-session affinity, all dirty files leave the tree in one atomic op. Concurrent sessions sharing a branch share a single stash-collision surface; sibling executor edits are absorbed into the stashing session's `stash@{0}` and silently dropped on the next `git stash drop`. Compounds with H7 (wrong-owner stash) and with Sonnet TEXT-ONLY hallucination at fan-out scale >5 (the reports trust the moment-of-edit return, not the post-stash disk state).

**Rule.** Three legs. **(1) Prevent:** on a shared branch with active executors, NEVER bare `git stash push -u` — scope to your own workstream with `git stash push -u -- <explicit-paths>`. **(2) Verify:** after ANY parallel fan-out of write-capable executors, EM verifies actual on-disk state via `grep -lr <expected-token> <scope>/ | wc -l` against reported counts BEFORE accepting `DONE`. Disk is the only signal that counts. **Recovery shape:** on suspicious count-vs-claim mismatch, `git fsck --unreachable --no-reflogs` surfaces the dropped stash commit (still in the object DB after `git stash drop`); recover via `git diff <stash>^1 <stash> -- <file-list> | git apply --reject`. Prefer plain `git apply --reject` over `git apply --3way` — the 3way variant reports "Applied cleanly" but may silently no-op against certain index states.

**Enumerating stash shapes — `save` is `push` under a deprecated name.** Any rule, guard, or review checklist that enumerates which `git stash` subcommands sweep the working tree must count `save` as a sweeper. It is the pre-2.16 spelling of `push` with an identical sweep; being deprecated changes nothing about what it does. The plausible-and-wrong grouping is `save` alongside `create`/`store` — those two genuinely do not touch the tree, and `save` reads like it belongs with them. Anyone writing the next such enumeration will reach for the same grouping, so state the sweep set positively — `push`, `save`, and bare `git stash` — rather than by exclusion.

### H26 — Auto-push post-commit hook missing locally + GitHub email-privacy reject (silent crash-insurance failure)

**Symptom.** A full work-day of commits on `work/{machine}/{date}` lives only on disk — `git log origin/work/{machine}/{date}` is empty or many commits behind local HEAD. On manual `git push`, GitHub may also refuse with `remote rejected … push declined due to email privacy restrictions`. Discovered at `/workstream-complete` → Verify Remote step, after the crash-insurance window has already closed.

**Trap — two independent failures on the same crash-insurance promise.**

1. **Layer A — installer drift.** The coordinator auto-push doctrine is *"every commit on `work/*` and `feature/*` branches pushes via a `.git/hooks/post-commit` hook."* That hook is a per-repo file written by the install/setup chain — not by `git config`, not tracked in the repo. A new repo, a freshly-cloned working copy, a `rm -rf .git/hooks/` recovery, or a `/repo-setup` run that skipped or silently failed the hook-install step all leave the repo with NO post-commit hook. Commits accumulate locally, the EM sees `git status` clean and `git log --oneline` healthy, and assumes pushed — there is no per-commit signal that auto-push didn't run. This is a per-repo, per-clone failure: machine-a can be hook-clean while example-game-repo on the same machine is hookless.

2. **Layer B — email-privacy reject.** Even with the hook installed and firing, `git push` rejects with `push declined due to email privacy restrictions` when the repo's `user.email` is the operator's public address but the GitHub account has "Keep my email address private" enabled. The hook's exit code is non-zero but the *commit* succeeded — local HEAD advances, the push silently fails, the EM sees no warning until the workstream-complete verify step.

Both layers fail silently along the same surface (no per-commit failure signal, no SessionStart probe before this audit shipped). One workday on Machine-a accumulated ~15 commits before the gap surfaced.

**Rule — two-layer fix; both ship on every coordinator install.**

- **Layer A — installer idempotency.** `/setup` and `/repo-setup` § 3f install `.git/hooks/post-commit` from `coordinator-auto-push` (per-repo, since `.git/hooks/` is per-clone). The installer is idempotent (re-running overwrites the file with current content; checksum/version sentinel decides whether to re-install). The former per-session re-assertion via `session-init.sh` is gone as part of the hook full-kill (`coordinator/hooks/hooks.json` has no `session-init` entry; see `coordinator/hooks/scripts/project-orientation.py:9-16`) — same fate as the `session-init.sh`-driven assertion of `coordinator-configure-git` / `coordinator-reap-stale-locks` (H21) / `coordinator-renormalize-index` (H23) above. Current callers: `coordinator-configure-git` from `coordinator/commands/install.md` and `coordinator/skills/repo-setup/SKILL.md`; `coordinator-reap-stale-locks` from `coordinator-safe-commit`'s pre-op self-heal (fail-open); `coordinator-renormalize-index` manual/test-only. A clobbered or cloned-without repo now self-heals only at `/repo-setup`/`/setup` re-run or `/workstream-complete`, not at every session start.
- **Layer B — email format that bypasses email-privacy.** Set `user.email` to the GitHub no-reply format (`<id>+<username>@users.noreply.github.com`) or document the alternative (turn off email-privacy in GitHub settings). The no-reply form is preferred because it composes with PMs who want the privacy default. `coordinator-configure-git` (per-repo) and `/setup` (global) assert this — surfaced to the operator at `/setup` with the remediation inline, not buried in `Verify Remote`.

**Why this is a concurrent-EM hazard, not just an install hazard.** Each concurrent EM session running on a shared workstream branch *individually* depends on the post-commit hook for crash-insurance. A hook gap on one machine while peers push normally produces a *partial* `origin/work/...` history — sibling commits land remotely, your local commits do not — and the asymmetry is invisible until a `/pickup` from another machine fetches the partial branch and proceeds against missing context. Composes with H14 (a concurrent `/workweek-complete` flips your tree mid-session): if Layer A is broken and your commits never reached origin, the workweek-complete sibling has no way to absorb them. The crash-insurance promise is per-session, per-repo, per-clone — assert it as such.

### H31 — Fan-out executors running git-stash/tsc/pop round-trips contend for `.git/index.lock` on a shared tree

**Symptom.** During a high-fan-out wave (N ≥ ~10 parallel write-capable executors), intermittent `failed to write commit object` / `fatal: Unable to create '.git/index.lock': File exists` errors appear on EM commits. Executors report clean tsc output, but the EM's per-file commits fail transiently.

**Trap.** When each executor runs a `git stash push` / `tsc --noEmit` / `git stash pop` round-trip to isolate pre-existing errors, all stash operations write `.git/index.lock` — one per executor, potentially concurrent with EM commits. At fan-out ~27, the lock acquisition from every executor's stash overlaps the EM's commit lock windows, producing intermittent collision.

**Rule.** Do NOT brief fan-out executors to use `git stash` / `pop` as a pre-existing-error isolation technique on a shared tree. Instead:

- Compute the pre-existing-error baseline WITHOUT stash: capture a committed baseline error count (e.g. `tsc --noEmit 2>&1 | wc -l`) before dispatch, and brief executors to compare against that baseline number — no stash needed.
- If a stash round-trip is unavoidable, brief executors to scope to their own paths only (`git stash push -u -- <explicit-paths>` per H25) and expect transient lock collisions; retry-after-seconds is acceptable for a single executor.
- Under high fan-out, the EM should expect transient `index.lock` failures from executor stash contention; retry the EM commit (the lock clears in seconds). Do NOT treat these as real failures requiring executor redispatch.

*Composes with H21 (orphaned index.lock from gc.autoDetach) and H25 (sibling stash absorbs executor edits). The root cause is distinct: H21 is a Windows gc artifact; H25 is a `push -u` absorbing peer edits; H31 is a fan-out-scale lock-contention surge from stash-round-trip tsc probes.*

---

## Triage discipline under concurrent EMs

### "Out of frame" / "concurrent-session contamination" is not a disposition — diagnose first, then route

The cheap reflex when a fast-suite failure looks unrelated to current work is to dismiss it as "concurrent-session noise / out of scope." This is the failure mode this rule exists to suppress. Read the failure message before classifying: a "concurrent CUDA OOM" may be a sibling workstream's own contract test catching a real VRAM leak in their uncommitted code — a real finding that needs surfacing, not dismissing. An "RSS-bound flake" with a self-documented `@pytest.mark.slow` xdist TODO is a backlog entry, not noise. **Route:** read the failure → name the workstream owner → write a finding (or cross-session memo per H12) for them. Dismissal is the reflex; routing is the discipline. Composes with H10 (path-filtered `git status` lies) and R3 (phantom failures from sibling dirty-tree) — those tell you *whether* the failure is yours; this tells you what to do once you know it isn't.

### Full-suite spins during concurrent EM activity are unstable signal — quiet re-spin before dispatching a fix

The shared work branch is a shared bus by design; xdist + many workers + concurrent EM commits amplifies every transient. Treating any single full-suite spin as authoritative is the failure mode — a 10m26s run with 3 failures can be a mid-update commit caught by a test oracle (concurrent class-name-metadata workstream commit landed mid-spin), an embedder subprocess timeout under GPU contention from a sibling A/B harness, and a sqlite WAL cleanup race under heavy I/O — none of which is a real test bug. **Discipline.** Before treating a full-suite failure as actionable: (a) re-run in isolation to check it's not a real bug; (b) `git log --since=<spin-start>` for concurrent EM commits touching the failing surface; (c) if both are clean, re-spin under quieter conditions before dispatching a fix. **Flake budget.** Under concurrent activity, ~1-2 failures per 4800 tests is the load-noise floor — treat 1-3 unrelated failures as noise unless they reproduce on a quiet re-spin. The structural enabler is a fast quiet re-spin (~1 minute) so re-runs stay cheap. Composes with R3 (single-failure phantom-check) — this is the multi-failure full-suite generalization.

### A picked-up memo that routes to a plan — reply is the task; do not auto-continue into the plan's execution

Actioning an inbound `ask` memo means *replying* to it (status, seam contract, disposition) — NOT sliding into executing the plan it references. When the memo says "please deliver C6-amend 2b," the reply is the deliverable; the memo told you the work exists, not that it's yours to drive. Auto-continuing into the referenced plan's execution risks colliding with a LIVE concurrent session already on it: in the documented case a sibling session had committed the plan amendment minutes after the memo and was reworking a test in the shared tree, and the memo-picker's "just keep going" into C4 + un-gate collided head-on. **Rule.** After replying to a plan-routing memo, run the § Detecting Concurrent Work at Pickup / Plan-Time check before touching that plan's execution.

### Agent convergence is confidence only when the agents' methods differ, not just their conclusions

Two agents agreeing is not corroboration when both made the same partial read of the same misleading region, or share the same false prior — the discriminator is whether the agreeing parties' *methods* could have failed the same way, never whether their conclusions match. A verbatim-quote demand broke a tie that a plain yes/no judgement call did not: forcing each agent to cite exact text, rather than render a verdict, surfaced that both were reading past the same gap. Two probes correlated through one shared doctrine corpus are not independent confirmation just because they returned the same answer. Before treating agreement as a signal, ask what would make the two readings independent — different source regions, different method (quote vs. judgement), different starting assumption — and if the answer is "nothing," the agreement is one signal, not two.

### Diff failure SETS against a HEAD worktree, never count and never stash the shared tree for a baseline

Triaging a shared tree's test failures by counting ("was it 3 failures before, 5 now?") hides that the *set* changed even when the count didn't, and a count comparison across two runs separated in time on a busy branch is not even measuring the same tree. Stashing the shared tree to get a "clean" baseline reintroduces the stash-sweep hazards above (H6/H7/H25) purely to answer a triage question — it puts every peer's uncommitted work at risk for a check that doesn't need it. Diff the failing test-name *sets* between the current run and a detached worktree checked out at HEAD instead: a detached worktree gives a genuinely clean baseline without touching the shared tree's index or stash ref at all.

**Caveat: a detached worktree can silently answer a different question for host-dependent tests.** A detached worktree with a symlinked/absent venv can make host-dependent modules skip at collection ("found no collectors") rather than run — reading that as "these tests are new, therefore the failures are ours" is an artifact of the worktree's environment, not evidence about the change. For host-dependent tests, baseline in the live tree instead: `git stash push -- <paths>`, run the two test IDs, `git stash pop` (verify `stash@{0}` is yours per H7) — one command, no detached-worktree environment gap. When a subagent must baseline (stash is EM-only), it can use `git diff <base> HEAD --stat` to see what changed without stashing. When a subagent's conclusion and its causal attribution disagree, test the conclusion itself — the attribution being wrong does not make the conclusion wrong.

### `git status --porcelain` on the failing test's own path settles attribution before it reaches the PM

Two suite runs separated in time on a shared working tree are not an A/B comparison for regression attribution — the tree moved between them, and so did every peer's dirty state. Before attributing a failure to your own change, check `git status --porcelain` on the failing test file's own path: if it is untracked or modified by something other than your session, the honest read is "not mine," not "regression." A wrongly self-attributed regression reaching the PM is a costlier near-miss than the extra `git status` call.

---

## See also

## verify HEAD before pausing release or spinoff on broken-today claim

Before pausing a release or authoring a spinoff based on a "broken today" claim, run `git log --oneline -- <cited-paths>` for concurrent-session work on that exact surface FIRST. Broken-today claims age in hours under concurrent EMs; the fix may have already landed. Apply: verify-before-act, not verify-after; never pause a release ceremony or open a spinoff stub on a broken-today premise without a HEAD check.

## concurrent rename + scoped commit can land delete-half without add-half

Concurrent rename plus your scoped commit can land the delete-half without the add-half, silently. When a sibling EM runs `git mv old-path new-path` concurrently, your explicit-path `git add -- old-path` will stage the deletion (because old-path is gone) but NOT stage the add (because new-path is a different path). Result: committed tree is missing the file. Apply: after a scoped commit on a shared branch, `git show --stat HEAD` to verify the expected add landed, not just the delete.

## H15 — Orientation-cache "in-flight concurrent" flag must be verified against live branch before building

Before planning or executing a ticket the orientation cache flags as "in flight under a concurrent session," grep the live branch for that ticket's commits FIRST. The in-flight flag is a STOP-and-check signal — parallel duplicate work is the failure mode. Apply: `git log --oneline --grep="<ticket-id>" origin/<branch>` before starting any work flagged as concurrent-in-flight.

## stash-pop conflict silently rolls back disk state in multi-agent sessions

Multi-agent stash-pop conflicts silently roll back disk state — the final reviewer reads a stale tree. In multi-agent sessions where multiple sessions may stash independently, stash-pop conflicts abort silently (no error message on stdout), leaving the file as it was before the pop. Use a WIP commit instead of `git stash` in multi-agent contexts. Apply: in any concurrent-EM session, replace `git stash push` / `git stash pop` with `git commit -m "wip: <context>"` / `git reset HEAD~1`.

## consumed/claimed or in_flight handoff means concurrent session already owns it

A `consumed` or `claimed` (formerly `consumed`) status, or an `in_flight` handoff frontmatter deployment_state, means a concurrent session already owns it. The `consumed_at`/`consumed_by` stamp — or its successor `claimed_at`/`claimed_by` (the on-disk corpus is mixed; read both) — is a collision signal; grep the shared branch and decisions dir before building on a handoff that shows this status. Apply: `git fetch && git log --oneline -- state/handoffs/<file>` before picking up any handoff; if `consumed_by` OR `claimed_by` is populated, stand down and surface to PM.

## Gate failure during long ceremony may be stale code — re-run before treating as real

A gate failure during a long ceremony (workweek-complete, parallel fan-out) may be stale checked-out code that a concurrent EM is actively fixing. Re-run the gate after sibling commits land before treating it as a real failure. Also: capture shared-file appends (week-changelog, orientation-cache) via commit message or a scoped append, not full-file Write, when a sibling may be doing full-file Writes concurrently.

## Split parallel data-pulls from single-owner schema-landing when N sessions build one shared store

When several concurrent spinoff sessions build one shared multi-source store (e.g. a registry fed by Asana + Drive + Jira + Confluence + fleet ingest), fan out the disjoint data *pulls* as independent parallel sessions — each writing to its own scratch dir is safe and genuinely concurrent. But land the shared *schema* (a single `schema.sql`, a shared constraint like a `CHECK` on a shared column) from ONE session, or serialize the commits: one owner consolidates the DDL and commits first, then each source materializes additively against the now-settled schema. Multiple sessions independently editing the same schema file in parallel produces silent collisions (a shared `CHECK` constraint edited twice, a table-name collision) that no git-staging discipline catches, because the sessions aren't fighting over the same commit — they're each correctly authoring a different piece of one file that was never supposed to have more than one author at a time.

## Amend a falsified decision record in place, retaining the superseded text

A ratified decision record's caveat can be falsified within the hour by evidence its own plan excluded, or its execution-status section can go stale once the state it asserts stops holding. Correct both by prepending an amendment and RETAINING the original text under a heading marking it false, rather than editing it away silently. A decision record is a record of reasoning, not just conclusions — silently editing a falsified claim teaches a later reader nothing about how the claim got there, and hides the class of error that produced it. Corollary: after any post-ratification execution, re-read the record's own status/execution sections — the sections most likely to go stale are the ones asserting what was NOT done.

## A guard's own tool-scope bugs are still a concurrent-EM hazard, not just an install defect

A tool-shaped gap worth naming even though the fix routes elsewhere: a commit guard's per-session content-provenance table only registers a hash when the session's own top-level process runs `Write`/`Edit`; a Bash-executed edit (`sed`, a `python -c` rewrite) or a dispatched subagent's `Write` both bypass that registration, so a later scoped commit can refuse with "on-disk content no longer matches the content this session last recorded" even though the diff is entirely the session's own work and no peer touched the file. It reads, at first glance, like contamination from a peer; it is actually the tool's own scope tracking failing to see edits it didn't make itself. Before escalating it as a peer-contamination incident, check whether the edit path bypassed the tool's own recording mechanism.

## Peer-session convergence can rescind a PM gate-override mid-plan

-> Relocated to [`ahead-direction-reconciliation-protocol.md`](ahead-direction-reconciliation-protocol.md).

## A hard dependency added to a shared helper reds sibling fixtures

Adding a hard dependency to a shared helper (an install-state writer, a resolver) breaks every
test fixture that called it without that dependency — including fixtures owned by concurrent
workstreams, where it surfaces as an unexplained contract-test red. When adding the dependency,
grep `tests/` for the helper's callers and fix their fixtures in the same commit.

## Re-keying a liveness or identity primitive

Before re-keying how liveness or identity is decided: run the named helper on disk to confirm it
works, grep **every** consumer of the old discriminator (not just the site where the bug surfaced),
and consolidate the discriminator into one helper that all of them call.

## A clean auto-merge can leave a stale call site

Merging work branches across machines can auto-merge a call site against a signature the other side
retired, with no conflict marker — a latent `TypeError`. After such a merge, grep call sites
tree-wide for every symbol whose signature changed on either side.

## Commit each chunk promptly while siblings are active

A sibling's scoped `git add -- <shared-file>` sweeps your uncommitted edits to that file into their
commit. Commit each chunk as soon as it is verified; do not batch commits on a shared branch with
active siblings.

## Ceremony-engine hazards under concurrent EMs (engine `wsc_resolve` / `wsc_commit`)

**Dormant path.** `/workstream-complete` does not call these ops; H34-H36 apply only to a caller that drives the engine ops directly. H36's shared-tempfile rule and H37's auto-scoping rule still bind any cross-call ceremony temp path or session-scoped review range.

The engine-owned `/workstream-complete` ceremony ops (`ceremony.wsc_resolve` → `ceremony.wsc_commit`) were built against a single-session tree; several of their steps read whole-tree or time-window state that is wrong on a shared `work/*` branch. The engine repo owns the ceremony engine, the doctrine repo owns the contract — the durable fixes below route to the engine repo via cross-repo memo; the per-incident recovery is the EM's.

### H34 — engine `wsc_commit` dirty-tree gate wedges on concurrent-EM peer files

-> Relocated to [`multi-channel-claim-discipline.md`](multi-channel-claim-discipline.md).

### H35 — engine `wsc_resolve` / `wsc_commit` mis-attributes a CONCURRENT session's consumed handoff

**Symptom.** `wsc_commit` HALTs at `handoff.archive_transition:stamp_only failed_critical 'consumed_by != current sid'` (symptom signature carried over from the pre-native-cutover era — formerly `coordinator-handoff-archive.sh:stamp-only failed_critical …`), or silently stamps a SIBLING workstream's `in_flight` handoff `shipped` — even though the commit / push / claim-release / completion-entry all succeeded (top-level `exit_code=1` masks a mostly-successful ceremony).

**Trap.** `wsc_resolve`'s disposition detection is a time-window heuristic, not `consumed_by`/`claimed_by`-keyed. On a shared branch it (a) mis-classifies a single-session memo-pickup (zero handoffs consumed) as `chain-terminal` and selects a handoff `consumed_by`/`claimed_by` a DIFFERENT sid as predecessor, or (b) returns `disposition=chain-terminal` with `consumed_handoff=null`, and `wsc_commit` Step 2.7 falls back to stamping the most-recent `in_flight` handoff — which under concurrency is a sibling's. Either path is a cross-session substrate write.

**Rule.** Before phase-2, verify `wsc_resolve`'s `consumed_handoff_path` against the grep-confirmed `consumed_by:<your-sid>` (or its successor `claimed_by:<your-sid>` — the on-disk corpus is mixed; grep both) handoff. Do NOT blind-re-run — it deterministically re-fails on the foreign handoff. Recovery: hand-correct `resolved_state`'s `consumed_handoff_path` (step_0 / 2.6.5a / 2.7) to your own `consumed_by`/`claimed_by`-verified handoff, then re-invoke (idempotent); or finish the archival bookkeeping manually with explicit-path commits, leaving peer handoffs untouched. engine-side fix (landed — the write path stamps `claimed_by`/`claimed_at`, formerly `consumed_by`/`consumed_at`): Step 2.7 must match the claim-holder against the current sid and never stamp a handoff whose claim-holder differs; `wsc_resolve` must populate `consumed_handoff` whenever it sets `disposition=chain-terminal` and filter chain-terminal candidates by current sid.

### H36 — Shared unscoped tempfile collides with a concurrent EM running the same ceremony

-> Relocated to [`multi-channel-claim-discipline.md`](multi-channel-claim-discipline.md).


## The warm engine can answer as another repo's session, and no env override corrects it

The warm engine served this repo's calls under a DIFFERENT repo's session identity, and no client-side override corrects it. Two surfaces wrote a live peer's session id where this session's belonged: `archive-stamp-cli claim-handoff` stamped `claimed_by` with a foreign id while the claim registry correctly held the artifact for this session, and the scoped-commit guard attributed a file to that same foreign session. Later `workstream-complete-assemble` refused outright with 'repo-identity: sid=<a peer session> session_root=<peer clone> resolved_root=<this clone> verdict=MISMATCH -- anchor cwd is a real, plausible directory outside repo_root', from both Bash and PowerShell with both shells inside this repo. The message points at cwd, which is not the problem. resolve_current_session_id's documented chain is COORDINATOR_SESSION_ID > CLAUDE_SESSION_ID > CLAUDE_CODE_SESSION_ID, and setting the highest-precedence tier to the correct id changes nothing -- the identity is not read from the caller's environment at all. warm-engine-stop fixes it only until some other session re-warms the engine, which can be seconds; it recurred mid-ceremony after a clean stop. The reliable route is to bypass the door and invoke the cold entrypoint directly -- `python <klabauter-clone>/coordinator/bin/<op>.py <args>` -- which runs in the caller's own process and resolves the right session. Tell: any coordinator CLI naming a session id or repo root that is not yours. Do not debug your cwd; check whose identity the engine is holding.

## A peer's report of a decision is not the decision: require a committed record with path and SHA

Cross-repo doctrine already says changes travel as a routed artifact, never an EM-to-EM verbal ask. The same holds for authorization: a peer session reporting "my PM approved this" is a claim about a decision. Require a committed record you can read yourself, by path and SHA; a bare message stays unmade. First-hand authorization typed by your own PM in your own session clears the bar; a relay never does.
Two failure modes: accepting hearsay authorization inbound, and appearing to offer a gate waiver outbound that you have no standing to give. When announcing your own authority, say who granted it and that it removes a wait on your side only; never describe it as routing around anyone's gate.

## A burst rate cannot tell "busy" from "finishing": ask the peers, do not gate on a metric

**Symptom.** A refactor is held behind "wait until the peers writing these files are quiet." The evidence is accurate (four commits in 90 minutes on the target files, one target dirty in a peer's tree) and the conclusion is wrong. One ask to the Group EM resolved it in twenty minutes: one session already intended to stand down, one held nothing in the paths, and the third's last blocking commit landed five minutes later.

**Trap.** Commit frequency lags activity and says nothing about remaining scope. The closing burst of a plan looks identical to the opening burst of one: same rate, same dirty files, opposite futures. The signal even runs backwards, because a session racing to finish commits faster than one working steadily, so the nearer peers are to done, the busier the gate reads. A peer's intent to stop leaves no trace in git. A release condition that keeps receding is a defect in the condition, not evidence the wait is working. Accurate data produced quickly to defend a hold is a smell.

**Rule.** A gate that reads a metric instead of asking a person can only measure the past. When release depends on what peers intend next, ask them, through the Group EM rather than DMing each session. Frame the ask so a refusal ("no, that costs us more than it costs you") settles it. Accept "after X" as good as "yes". A file's last committer is not its current holder. Treat a threshold on someone else's behaviour, with no one asked and no date, as the tell.

## Reconciling a plan against concurrently landed work

When other workstreams have landed commits on a plan's write files between drafting and execution, reconcile before dispatching:

- Read what landed and adjust the affected chunks, including new arguments or contracts that the change must preserve.
- Executors locate target blocks by content, not by the plan's line numbers, and replicate the current on-disk blocks byte for byte.
- Check that the holder of each colliding plan claim is live. When every holder is dead, this is ordinary reconciliation against landed work, not a reason to stand down.

## A clean-tree publish gate on a shared checkout is a race

A publish that reads the working tree and requires it to be clean needs a quiet window that concurrent sessions may never leave. In one case on 2026-08-04, an attempt began with 4 dirty paths and ended with 30. Overriding the guard ships uncommitted work, and narrowing the gate to publish-relevant paths still did not make the window catchable.

The remedy adopted was to materialize the publish from `git archive` of committed HEAD for each contributing root, which turns a window that has to be won into a state that can be reached.

## Git maintenance: what reaps what with gc.auto 0

Measured 2026-08-30 on git 2.55.0.windows.5:

- `git gc --prune=now` does not remove a stale `.tmp-*-pack-*` file that has no `.idx`. Setting `gc.auto 0` removes the producer of this class, not a reaper, so orphan tmp packs need their own sweep.
- `git gc` does prune unreachable objects (after `gc.pruneExpire`). The incremental strategy only packs and repacks them, so it needs an explicit prune leg or unreachable history accumulates.
- The orphan-pack sweep lives in the engine's git-maintenance operation, on the daily and weekly tiers; the prune is weekly. Both stay off the commit path.

_Source dated 2026-08-30; the tiers were checked against the engine 2026-12-23._
