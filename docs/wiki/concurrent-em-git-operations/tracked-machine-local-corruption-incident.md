---
title: Tracked Machine-Local State — 2026-07-28 Cross-Machine Corruption
status: active
kind: doctrine-wiki
created: 2026-07-28
---

# Tracked Machine-Local State — 2026-07-28 Cross-Machine Corruption

## Overview

One root cause, one amplifier, one diagnostic trap, and a second instance of the same root
cause, discovered on the same day in the same file family (`~/.claude/settings.json` and its
sidecars). Kept together here because each step explains why the next one was possible.

**Status: partially remediated, not closed.** The tracked-file leaks (§ 1, § 4) are fixed and
gitignored. The two SessionStart guards (§ 5) are registered but confirmed **not running** on
this machine — `settings.json` still carries no `hooks` key and the kill-switch is re-armed. The
pre-commit fail-loud rewrite (§ 5) exists on disk but is not yet installed as the live hook. Don't
cite this page as evidence the guards are active; re-check `~/.claude/settings.json` and
`.git/hooks/pre-commit` directly before relying on either.

## 1. Root cause — a tracked machine-local kill-switch, untracked, propagated as a deletion

`~/.claude/.coordinator-hooks-disabled` disables coordinator hook generation on a machine that
cannot afford it (Windows spawn tax). It was **tracked** in the synced
`~/.claude` meta-repo — a decision that belongs to one machine, committed into a file both
machines pull from. A second machine untracked it ("untrack machine-local coordinator
state"). Untracking a file does not just stop future syncing of it — `git rm --cached` stages a
**deletion**, and that deletion is exactly what the next `git merge` on every other machine
applies. This Mac's merge deleted the marker locally, re-enabled hook generation, and
`settings.json` acquired a hooks block baked with paths that only exist on the machine that
generated it.

**The generalization:** untracking a machine-specific value out of a shared tracked file is not a
no-op for peers — it is a destructive operation that *propagates* on their next pull, in the
direction of "re-arm whatever the tracked value was suppressing." Sequence it: land the value's
new home (a `.local` file, a `machine-local/` registry key) and confirm every peer already reads
from there, *before* removing it from the tracked file, not after. See
`machine-local-registry.md § Untracking a machine-specific value from a shared tracked file` for
the existing multi-consumer-sweep procedure this incident adds a sync-direction to: that section
covers readers/writers on one machine; this incident is about what a *peer machine's pull* does
with the same untrack.

## 2. The amplifier — hook-layer corruption disables the tools needed to repair it

A `settings.json` hooks block pointing at commands that resolve on a different machine doesn't
fail loudly — it fails every PreToolUse gate silently. Bash, Write, and Edit all die, because the
guard hooks that gate them are the corrupted thing. There is no in-session repair path once this
happens: every tool an agent would use to fix the file is downstream of the file. The operator had
to run recovery commands (`cp` from a known-good copy) by hand, twice, because the session
literally could not act on its own filesystem.

**The generalization:** a config file that both (a) controls whether your tools work and (b) is
itself the thing that can get corrupted is a single point of failure with no self-healing path.
Any guard protecting such a file must assume it will need to act from *outside* the session that's
locked out — see `settings-integrity-guard.md`, which exists specifically because a SessionStart
hook is the one thing that still runs on a fresh boot even after a mid-session lockout (it cannot
fire mid-session, which is a known residual gap — see that page's own limitations).

## 3. The diagnostic trap — uneven tool failure is not evidence about config state

While the corruption was live, failures did not present uniformly and the pattern shifted between
observations: Bash died while Write still worked; later, Write died too. Two agents independently
drew opposite wrong conclusions inside the same ten minutes — one read a real second corruption as
a stale report from before the first fix; another read it as a cached-config artifact that would
clear on its own. Both were reasoning from tool-call success/failure as if it were a reliable
proxy for "is the config healthy right now." It isn't: hook matching, async timeouts, and
partial-failure ordering all make tool-level symptoms noisy and non-monotonic during an active
clobber.

**The generalization:** when a config file itself might be the thing that's broken, the only
trustworthy check is reading that file directly — not inferring its state from which tools
currently work. Tool failure is a symptom to notice, never evidence to reason from about what the
underlying state is.

## 4. The same trap, second instance — the recovery source became the poison

`.settings-last-good.json`, the snapshot `settings-integrity-guard.md`'s clobber-guard
auto-restores from on an unhealthy boot, was *also* tracked and *also* held machine-absolute hook
paths — 37 of them, per that commit's own message. Tracked, this means a
losing machine does not merely inherit a bad `settings.json` on pull — its own repair mechanism
installs one, because the restore source is itself the cross-machine leak.

It gets worse than "tracked and leaky": the guard's health predicate is a single check —
`enabledPlugins` non-empty (`settings-integrity-guard.md § Mechanism`) — and never inspects
whether the hook *paths* inside a healthy-looking `settings.json` actually resolve on this
machine. A `settings.json` carrying the wrong machine's hook commands still has a populated
`enabledPlugins` block, so it reads as HEALTHY, and the guard's own on-healthy-boot behavior is to
refresh the snapshot from exactly that file. The snapshot was later found holding all 37
machine-absolute hook paths — the clobber-guard had snapshotted a foreign-machine config as
"known good," because nothing in its health check looks at path shape. The mechanism that is
supposed to be the escape hatch had, by design of its own predicate, no way to tell "healthy for
THIS machine" from "healthy-shaped but poisoned."

The intent to untrack the snapshot initially failed on top of this: `git commit --
<paths>` commits the **working-tree** state of the given paths regardless of what's staged, so a
`git rm --cached` staged for those paths was silently overridden and the macOS-path content was
committed anyway — the very machine-absolute snapshot the fix was trying to remove. A follow-up
A later commit recorded the deletion correctly. The corruption itself landed via a blind
whole-tree "safety" commit made while the sidecar was still dirty with local paths —
see § 6. The sharpest fact in the whole incident: recovery ultimately depended on an *error* — the
one clean copy of the config that survived came from the accidental working-tree commit,
not from any deliberate backup. The system's designed recovery path (the snapshot) had degraded
into the poison; the thing that actually saved the machine was a bug in an unrelated `git commit`
invocation.

**The generalization:** a recovery/snapshot mechanism's own storage is part of the attack surface
it exists to protect against, and its health predicate must validate the *thing that actually
matters* (here: path shape / machine identity), not a proxy that happens to correlate with health
in the common case (here: plugin-count non-zero). If the thing you restore from can itself carry
machine-specific state, tracking it recreates the exact hazard the restore is meant to fix. Both
`.settings-last-good.json` and `.settings-clobbered.bak` are now gitignored, regenerated
per-machine, never committed — verify this holds before trusting the guard again if either file
reappears in `git status`. The predicate gap (health check doesn't validate path shape) is not
fixed by the untracking alone and remains open.

## 5. Guard inertness — absence of enforcement must not be indistinguishable from enforcement passing

While chasing the above, five separate guards were found wired to nothing: `guard-settings-
integrity.py` and `guard-foreign-platform-paths.py` had passing test suites (6+ tests each) but no
entry in `hooks.json` — they were written, tested, and never invoked. All three meta-repo
pre-commit gates (`coordinator-precommit-exec-bit-check`,
`coordinator-precommit-foreign-platform-check`, `coordinator-precommit-settings-tracking-check`)
resolved against a `coordinator/bin/` path that stopped existing once the executable surface
migrated to the engine repo — every invocation hit a missing file.

Every one of the five shared the same shape: `if [ -f "$script" ]; then ... fi` (or the Python
equivalent). A missing script skips silently and the hook still exits 0. Passing unit tests on a
guard nobody wires reads as coverage on a dashboard and is not coverage in practice — the tests
prove the function works in isolation, never that anything calls it.

**Fixing the wiring surfaced a second, deeper layer of the same defect: registration is not
delivery.** `hooks.json` gained entries for both SessionStart guards — but
`--plugin-dir` hook delivery is dead on this install (harness bug #38699, `external-plugin-live-
resolution.md § Hook-delivery`); the plugin manifest's `hooks.json` does not fire hooks at all on
this machine. The only surface that actually delivers is `~/.claude/settings.json`'s own baked-in
`hooks` block, and as of this writing that key is **absent** — deliberately: the PM and EM
stripped it by hand to stop the bricking described in § 2/§ 6, and `.coordinator-hooks-disabled`
is re-armed to keep it that way. So both guards are registered in the plugin's own manifest and
**neither runs on this machine.** Presence in `hooks.json` is necessary and not sufficient; it is
the same failure this section's tripwire names, one layer up — a hook declared in a surface that
does not deliver is indistinguishable, from the outside, from a hook that was never written. The
pre-commit chain is a genuinely separate case: it fires via git itself, not through
`--plugin-dir`/`settings.json` at all, so its fail-loud rewrite is not subject to this same gap —
but as of this writing the live `.git/hooks/pre-commit` still runs the earlier warn-and-continue
draft (`_cc_gate()`, prints a stderr WARNING and returns 0 on a missing helper) rather than the
fail-loud rewrite. That warn-and-continue shape was explicitly considered and **rejected**: a
warning on stderr during a scripted commit is seen by nobody, and is the original silent-skip
defect in a louder costume, not a fix for it. The fail-loud replacement
(`install_meta_repo_precommit_hook.py` — named `BLOCKED` banner, `exit 1`, documented override
env var) exists on disk and is mid-flight to being installed as the live hook.

**The generalization:** *absence of a guard must not be indistinguishable from the guard passing —
at every layer between "written" and "actually blocks something."* A conditional-existence check
(`[ -f ]`, `try`/`except FileNotFoundError`, an `if module:` import guard) that silently no-ops on
"helper not found" is one instance of this; a manifest entry in a surface that doesn't deliver is
another, one layer up, that mechanically looks fixed (the entry is right there in the diff) while
still not running. And a warn-and-continue guard — the tempting middle ground between "fail loud"
and "skip silent" — is not a third option: nobody reads build/commit stderr, so it degrades to
silent in practice. Don't count a guard as verified until you've watched it actually block the
thing it targets, in production, not just watched its unit tests pass or its registration land.
Related but distinct: `coordinator-tripwires.md § BASH-POLICY-DENY-GUARD-FAIL-OPEN-INVERSION`
covers a *lookup-miss* fail-open inversion inside an already-invoked guard; this section covers
two earlier steps — the guard never being invoked at all, and the guard being invoked from a
surface that itself never fires.

## 6. Self-inflicted case — validating a guard by running the destructive operation against live shared config

The clearest instance of § 3's trap was authored, not just observed. Under manufactured urgency
(recorded separately: `state/lessons/2026-07-28-the-em-manufactured-urgency-for-a-risky-low-value-
action.yaml`), an EM pushed a merge into the live, shared `~/.claude` meta-repo and it corrupted
the machine's hook config on contact — Bash, Edit, and Write all went down, recovered only by hand.
With the mechanism now demonstrated rather than theorized, the EM retried the *same* merge a
second time, this time behind a checksum guard it had not exercised against this failure mode
before — and bricked the machine again, the same way.

**The generalization:** a guard is unverified until it has been exercised against the actual
failure it's meant to catch, on disposable state. The correct place to find out whether a new
checksum/integrity guard would have caught a given corruption is a throwaway `CLAUDE_CONFIG_DIR`
sandbox seeded with the bad state — exactly the 5-branch manual coverage run documented in
`settings-integrity-guard.md § Testing` — never the operator's live, shared, currently-working
config. "The guard should stop this" is a hypothesis; running the real operation against
production to find out is not how you test it, it's how you find out the hard way, and the second
attempt after the first failure had already supplied the disconfirming evidence.

## Cross-references

- `settings-integrity-guard.md` — the SessionStart clobber-guard this incident hardened (wiring,
  gitignored sidecars, known limitations, testing procedure).
- `machine-local-registry.md § 9` (tracked baseline + `.local` overrides) and its
  `§ Untracking a machine-specific value` subsection — the general procedure this incident's § 1
  adds a peer-pull propagation case to.
- `coordinator-tripwires.md § BASH-POLICY-DENY-GUARD-FAIL-OPEN-INVERSION` — a related but distinct
  guard-degradation shape (active guard, lookup miss) vs. this incident's § 5 (guard never wired).
- `cross-machine-path-leak-is-a-recurring-class` (session memory) — three distinct instances of
  the same leak class in one day.
  authorization/urgency angle on § 6's incident; this page covers the technical-practice angle.
  written mid-investigation; some of its "unresolved, unidentified writer" framing was settled by
  the commits cited in § 1 and § 4 above.

## Committing the Union When Hunk-Isolation Is Unavailable — Dual-Credit and PM-Relay

*Relocated from `scoped-safety-commits.md`.*

**When two sessions leave uncommitted edits on the SAME file and the hunks cannot be cleanly separated into a private staged blob (§ The hunk limit), an explicit-path commit absorbs the sibling's work — commit the union with honest dual-credit + PM-relay; do not silently absorb or stall.**

`git add -- <file>` stages the WHOLE file regardless of which hunks are yours. `git add -p` (interactive hunk selection) is retired (§ The hunk limit); when the diff will not split cleanly along hunk boundaries for the non-interactive staged-blob route either, there is no mechanical isolation path left. Stalling (waiting for the sibling to commit) risks losing your own work if your context compacts or the session ends. Silent absorption is dishonest and misattributes the sibling's code to your subject.

**Procedure when you detect the union situation:**

1. Before committing a shared hot file, `git --no-optional-locks diff -- <file> | grep` for foreign workstream markers (commit-message keywords, variable names, function names specific to the sibling's workstream) to confirm the union.
2. Commit the file explicit-path with a commit-body `NOTE:` crediting the sibling workstream: what was absorbed, that it will be reviewed at their workstream-complete, that you authored none of the absorbed hunks.
3. Tell the sibling EM yourself (SendMessage if its session is live, a memo if not) that their work landed under your SHA, so it does not re-commit it.
4. Scope your own code review to EXCLUDE the absorbed foreign hunks — name them out-of-scope in your reviewer brief.

**De-risking context:** on a `UBT-PENDING` stack where chunks commit pre-review and review runs at each workstream's own workstream-complete, checkpointing a sibling's code under your SHA does NOT bypass their quality gate — the only real cost is attribution. The `NOTE:` in the commit body is the attribution recovery mechanism.

*Empirical basis (a real incident from a domain-plugin deployment):* C8-3/C8-5/C8-5b all edited `ExecFlowLowering.cpp`, which a concurrent switch-timeline-mappers session kept leaving uncommitted SW-3/TL-3 work on. Three commits absorbed sibling hunks; each carried a NOTE crediting the workstream. Sister to §  (path-scoped add doesn't scope hunks within a file) — this is the procedure when  applies and interactive hunk selection is unavailable.

### Staging your own hunk to protect a peer's exposes YOU to that peer's next commit

**Rule.** Hunk-staging your own change into the shared index to keep a live peer's uncommitted lines out of your commit (§ Committing the Union above) protects the peer and exposes you: the index is shared, so the next commit on that path by ANY session — a peer's own pathspec commit, a blanket safety commit, a stop-hook auto-commit — takes your staged hunk with it. You are not holding your change in a private area; you have handed it to whoever commits next. It happened twice in one session, each time deliberately hunk-split for a peer's benefit: a doctrine entry staged to keep a peer's in-flight work out of the commit landed inside that peer's own unrelated commit whose message never mentions it; a test file staged pending review landed inside a broad human "safety" commit spanning dozens of files. Content survives both times; attribution and the explaining message do not, and the sweeping commit typically carries no trailer for the real author, so downstream attribution/coverage/provenance surfaces misreport the cause.

**Discipline.** Commit a staged, filtered hunk in the same breath as staging it — the window between `git apply --cached` and your commit is the whole exposure, and on a busy tree it is measured in seconds. Where a wait is genuinely unavoidable, keep the change in the working tree and out of the index instead, and re-derive the hunk split at commit time; an uncommitted worktree hunk is still sweepable by a pathspec commit, but it is not handed to every bare `git commit`. Before re-attempting a deferred commit, check `git log -S'<distinctive string>' -- <path>` — an empty hit on a path you know you edited means it already landed under someone else's message, not that your edit vanished. When it does happen, do not rewrite history to reclaim attribution; record what landed and where.

## SC-DR-010 — Path-Scoped `git add` Does Not Scope Hunks Within a File

*A real incident on a sibling repo's addon:* `git add -- path/to/file.py` stages the ENTIRE file, not just the hunks your executor edited. If another concurrent session also edited that file, its hunks ride your commit. The scoped-commit discipline protects against cross-file contamination but does NOT protect against cross-hunk contamination within a shared file — see § The hunk limit above for the current ruling and route. When a file you edited is also in another session's declared scope, use the non-interactive staged-blob route (`git apply --cached` your hunk into the shared index, then commit at once via `commit_v2`'s `prefer_staged`) to stage only the hunks from your changes; `git add -p` is retired, being interactive and blocked for a dispatched agent. Treat `Edit` + path-scoped `git add` on a contested file as blanket-staging by another name — it includes every modification on disk at commit time, not just yours. (source: a real incident on a sibling repo's addon)

**Path scoping is not authorship scoping, and knowing the rule does not make you immune to it.** `git commit -- <path>` answers "which files", never "whose hunks" — git has no concept of which agent wrote which line of a dirty file, so on a file only one agent is touching the two questions have the same answer, and diverge silently, with no error and no conflict, only once a second agent starts touching the same file. In one incident an EM ran ten parallel agents against a shared branch, had explicitly named this exact hazard earlier in the same session and instructed every agent to re-read files before editing to avoid it — and still committed `dispatch_checks.py -- <path>` for one agent's fix while a second agent's uncommitted hunks were live in the same file, sweeping them under a message that described only the first agent's change. The safeguard applied (path scoping) did not address the failure it was worried about (authorship); diff the file before committing whenever more than one concurrent agent may have touched it, per the discipline above.

## SC-DR-011 — Shared Registration/Index File: Absorbed Edits Can Ship an Untracked-Import HEAD

*A real incident on a sibling repo's addon:* Committing a shared registration file (a hookimpl list, plugin registry, module index, `__init__.py`) with `git add -- <path>` is the  hunk-contamination hazard with a second-order failure: the absorbed sibling edits frequently introduce `import` statements whose target modules are still `??` untracked. The resulting commit ships a HEAD that imports modules absent from git — a latent broken-clean-install, invisible on the author's disk and (if the loader graceful-fails on `ImportError`) a silent non-registration on a clean checkout.

Incident: tc-34 the incident commit was the first to land four chunker-spec registrations because `git add -- __init__.py` swept in three concurrent sessions' (tc-35/tc-5/tc-6) uncommitted edits; all four target modules were untracked, so HEAD imported four nonexistent-in-git modules.

**Rule — before committing any shared registration/index/`__init__` file under concurrent EMs:**

1. `git diff --cached --name-only` to see the FULL absorbed set (the  / H1 baseline — never skip it on a shared file).
2. For every new `import` / `from … import` the commit introduces, confirm the target module is `git ls-files`-tracked. An import of an untracked sibling module is a HEAD-break, not a harmless extra.

Fix-forward when you find absorbed registrations: commit the referenced impls+tests too (if complete and green on disk) — turn the latent break into a real landing, don't revert the registration. This is the *committing-EM-as-victim-of-absorption* direction; the inverse (a sibling's session-end absorbing YOUR edit) is the complementary hazard, catalogued elsewhere. (source: a real incident on a sibling repo's addon.)

## SC-DR-013 — A `git checkout HEAD` Discard Can Resurrect via a Later `git stash pop` Into a Publish

*Source: the meta-repo. [universal]*

During a release, an unreviewed change was discarded via `git checkout HEAD -- <paths>`. Later, a `git stash pop` (the stash had captured the discarded change before the checkout) returned it to the working tree. Because the subsequent publish/percolate script copied from the **working tree** (not from a committed ref), the resurrected change percolated to the OSS repo unnoticed — caught only at cleanup.

**Rule.** A `git checkout HEAD` discard is not durable across a stash round-trip. Before any publish/percolate operation that copies the **working tree** (vs. a committed ref): re-diff the tree against HEAD (`git --no-optional-locks diff -- HEAD`) to check for changes you thought you discarded. Or publish from a committed ref explicitly, not from `$PWD`. Composes with §36 (stash-pop-after-no-op applies stale unrelated stash) — the resurrection mechanism is the same.

## SC-DR-012 — A Pre-Commit "No Stray Staged" Check That Prints But Doesn't Halt Is Theater

*A real incident from a domain-plugin deployment:*

## concurrent git add -A silently absorbs in-flight executor output

A concurrent `git add -A` sweep (lint, format, or distill ceremony) on the shared branch silently absorbs another EM's in-flight executor output — files the other executor just wrote get committed under the sweeping EM's name before the executor has a chance to commit them. Rule: commit each chunk scoped and immediately after the executor returns, verified against disk rather than chat — explicit paths (`git add -- <paths>`), before any broad sweep runs.

**A pre-commit "no stray staged" check that prints but doesn't halt is theater.** Under concurrent EMs, the check must unstage or abort on detection — echoing the offending path then committing anyway (the `grep … || echo` shape) re-attributes a sibling's work.

### Scoped `git add -- <paths>` silently absorbs pre-staged orphan operations from concurrent sessions

*Source: a real incident on a sibling repo. [universal]*

**Rule.** Scoped `git add -- <paths>` controls only what gets staged in *this* call. Pre-staged operations (a `git rm` deletion, an `add` from a concurrent session) are already in the index, and a subsequent `git commit -- <paths>` does NOT confine the commit to your pathspec when sibling ops are already staged — the orphan op rides along into your commit. Visible only post-facto in `git show --stat <sha>`.

*Case.* An RSS-cap commit used `git add -- <explicit-paths>` (correct discipline) but a concurrent session's handoff-archival flow had already staged a `git rm` of an unrelated handoff file. The deletion rode into the RSS-cap commit as a `delete mode` line for a file the workstream had no business deleting. (a real incident on a sibling repo)

**Discipline.** Between scoped safety-commits on a shared branch:

1. Run `git diff --cached --name-only` to enumerate the FULL staged set (not just your scope).
2. If anything is staged that isn't yours, either (a) `git reset HEAD -- <foreign-path>` to unstage before committing, or (b) push the orphan op into its own scoped commit first.

The existing "explicit paths only" language doesn't cover this pre-staged-orphan interaction — the `git diff --cached --name-only` pre-check is the fix.

### `git commit -- <paths>` pathspec silently drops modified-tracked files when mixed with new untracked files

*Source: a real incident on a sibling repo. [universal]*

**Rule.** Naming both modified-tracked and new-untracked paths in the same `git commit -m "..." -- <paths>` invocation reliably commits only a subset — often only the new files. The trailing-pathspec scope guarantee assumed elsewhere on this page is asymmetric to the index/worktree state of each named path; mixing the two states in one pathspec breaks the guarantee. **Do NOT fix this by dropping the trailing pathspec** — a bare `git commit -m "..."` (no `-- <paths>`) commits the *entire* staged index, which on a shared branch absorbs whatever a sibling session has pre-staged (§ "Scoped `git add -- <paths>` silently absorbs pre-staged orphan operations" above; § "Always pass `-- <paths>`" below) — trading a mixed-pathspec drop for a strictly worse foreign-absorption hazard. The correct remedy is the split-commit form in the Discipline paragraph immediately below: two scoped commits, each with its own trailing pathspec, one for the modified-tracked paths and one for the new-untracked paths.

*Case.* daemon-perf C5 named 7 paths in one `git commit -- <paths>` invocation; only 3 committed. The 4 silently-dropped files were the modified-tracked ones (likely a Git-for-Windows pathspec interaction with rename-detection on the mixed state). The dropped files looked committed in chat reasoning and were caught only by post-commit `git show --stat HEAD`. (a real incident on a sibling repo)

**Discipline.** On a shared branch — the default case in this repo (concurrent EM sessions are routine, not an edge case) — split the modified-tracked and new-untracked paths into **two scoped commits, each with its own trailing pathspec**: `git add -- <modified-paths> && git commit -m "<subject>" -- <modified-paths>`, then the same for `<new-paths>`. Each commit keeps the trailing-pathspec scope guarantee against foreign staged content; splitting avoids the mixed-state drop this section documents. The bare `git add -- <all-paths> && git commit -m "<subject>"` (no trailing pathspec, "let the staged index drive the commit") is a fallback for a genuinely single-session tree only — on a shared branch it reintroduces the foreign-staged-absorption hazard the trailing pathspec exists to close (§ "Always pass `-- <paths>`" below). Composes with § Post-commit `git show --stat` verification on shared branches (the catch when the mixed-pathspec trap fires anyway) and § Atomic stage+commit gesture (stage+commit for each split commit still runs in one Bash call each).

*Incident.* A broad `git add tasks/ docs/` swept a concurrent EM's plan and a 29K-line `diff.patch` into a distill commit. The grep flagged the offending paths; the commit ran regardless; fix-forward `git rm --cached` recovered — but the commit had already landed on the shared branch.

**Rule:** gate the commit on the check's exit (non-zero → abort), or stage by explicit file list only — a directory-scoped `git add` is never safe on a shared branch. A check that only prints is identical to no check for the commit that follows it. Extends the Why-This-Exists § concurrent-EM hazard catalog.

### SC-DR-014 — Unambiguous-command-class PreToolUse blocks skip the Phase-5 soak gate

**Ratified-by:** PM, following 4 cross-contamination incidents in one day.

**Decision.** A PreToolUse Bash hook that pattern-matches an unambiguous command-construction class may ship in deny-mode from day one, bypassing the  / Phase-5 Readiness warn-first soak gate, **iff all three of the following hold:**

1. **Literal pattern-match on command tokens.** The hook's deny condition is a literal-string or short-regex match against the Bash command string, with no semantic interpretation.
2. **No per-session state computation.** The deny decision does not depend on `touched.txt`, `coordinator-sessions/`, session-id resolution, scope-membership math, or any other per-session state — i.e., the same command from any session yields the same outcome.
3. **Zero documented legitimate in-repo use outside the override env var or helper-internal marker env var path.** All sanctioned uses of the matched pattern are reachable through the override env var (or a helper-internal marker env var). No skill, hook, or workflow legitimately needs the raw pattern outside those override paths.

**Rationale.** The Phase-5 soak gate () was designed for the *scope guard* in `validate-commit.sh` Check 5, which performs a non-trivial scope-membership computation against `touched.txt`. That computation has real false-positive risk (session-id misidentification, orphan-class warnings, stale sentinel state) — the 14-day soak existed to bound it empirically. An unambiguous-command-class block has near-zero FP risk by construction; soaking a block whose FP rate is ≈0 wastes the 14 days during which the bug it prevents continues to occur.

**Qualifying example.** `block-blanket-git-add.sh` (folded into the coordinator engine's `coordinator_core.bash_guards` via `preuse-bash-dispatch.py`; the old shell-script version removed) (BLOCK-BLANKET-GIT-ADD tripwire) satisfies (1) literal `git add -A` / `git add -u` etc. pattern; (2) cwd-equality + env-var checks only, no per-session state; (3) the only legitimate blanket-add paths are `coordinator-safe-commit --blanket` (carve-out — uses helper-internal marker env var `_COORDINATOR_SAFE_COMMIT_INTERNAL_BLANKET`) and emergency callers (carve-out — uses public override env var `COORDINATOR_OVERRIDE_BLANKET_ADD=1`). Both satisfy criterion (3) — each reachable through the override env var or helper-internal marker env var path. Ships deny-from-day-one.

**Non-qualifying counter-example.** A hypothetical `block-git-push-force.sh` would satisfy (1) and (2) but fail (3): `git push --force-with-lease` has documented legitimate cross-branch sync use cases outside any override path. Such a block must go through the Phase-5 soak gate, not under .

**Doctrine pointer.**  (Phase-5 soak) still governs scope-membership-class blocks.  carves out *only* unambiguous-command-class blocks. The two are complementary;  does not amend or weaken  for its actual domain.

**Superseded in scope by  below.** Criterion (1) here reads on the Bash command string, which is one instance of the real discriminator, not the discriminator itself. A guard that qualifies under this record still qualifies; a guard that reads structured content rather than a command string is ruled by , not by stretching this one.

### SC-DR-015 — The trailing pathspec is a proxy for scope, valid only while index and worktree agree

**Ratified-by:** EM, following the incident described below. Break-class
correctness fix under the EM engineering remit — not PM-ratified. 's PM ruling is narrowed
by a condition, not reversed, and the blanket-add prohibition is untouched; a PM overturn of this
discriminator would restore an empirically-demonstrated data-loss path.

**The ruling.** `git commit -- <paths>` commits **worktree** content for those paths and **bypasses the index**. `git commit` with no pathspec commits **the index** — including any path a concurrent session staged. Neither form is unconditionally safe on a shared tree; they fail in opposite directions.

**The trailing pathspec is not the scope guarantee — it is a cheap proxy for one, and the proxy is only valid while the index and the worktree agree on those paths.** Choose by that condition, which you can always check:

- **Index and worktree agree for your paths** (you edited, you staged, nothing else changed them) — the common case. Keep `git add -- <paths> && git commit -m "<subject>" -- <paths>` as a single atomic Bash call.  is unchanged here: the trailing pathspec still closes the concurrent-`git add -A` race across the stage→commit window, and that race is real.

- **You deliberately staged something the worktree does not match** — partial-hunk staging, `git apply --cached`, or any file where a peer's uncommitted edit sits alongside yours. Here the trailing pathspec **destroys your staging silently**. **Do not fall back to a pathspec-less `git commit` on a shared branch** — see the amendment immediately below; use a private index.

**The hazard applies even with no staging step on your side at all.** A tight, well-scoped pathspec commit — `git commit -F msg -- <paths>` over an explicit per-file worklist, the recommended scoped-commit shape, with no `git add` and nothing deliberately staged — still silently absorbed a concurrent session's uncommitted worktree edits to the same paths, because a trailing pathspec always commits *worktree* bytes for the named paths regardless of whether anything was staged. No blanket-add guard fires on an explicit pathspec, and no staging step exists for a divergence warning to catch. Scoping the pathspec tightly is not protection by itself — it is what selects *which* peer's in-flight worktree edits get taken when a path is shared. Before a pathspec commit on a shared branch, diff each path and confirm every hunk is yours; where a file mixes your work with a peer's, commit the clean files and leave the mixed ones rather than reverting hunks you did not write. 
**Read this before following the bullet above.** Committing from the shared index with no pathspec, even after proving the staged set is yours via `git diff --cached --name-only`, does not close the hole: the index is shared across concurrent sessions, so a peer can stage between your check and your commit — a real TOCTOU window, not a theoretical one. This is not a hypothetical edge: an EM following this page's own then-current text produced two same-day incidents by exactly this route — the verify-then-commit fallback was followed to the letter and still absorbed a peer's stage in the gap. 's fallback, as first written, was itself unsafe; the private-index recipe below exists because the fallback it replaced could not be made safe by tightening the verification step further.

**So on a shared branch there are not two options, there is one.** For the genuinely-diverged case, isolate the commit from the shared index entirely with a private one:

```bash
OLD="$(git rev-parse HEAD)"                               # resolve HEAD exactly once
TMPIDX="$(git rev-parse --git-dir)/tmp-index-$$"
cp "$(git rev-parse --git-dir)/index" "$TMPIDX"
GIT_INDEX_FILE="$TMPIDX" git reset -q HEAD -- .          # drop every peer entry
GIT_INDEX_FILE="$TMPIDX" git add -- <your-paths>          # or update-index for a hand-built blob
TREE=$(GIT_INDEX_FILE="$TMPIDX" git write-tree)
NEW=$(git commit-tree "$TREE" -p "$OLD" -m "<subject>")
git update-ref -m "<subject>" HEAD "$NEW" "$OLD"          # compare-and-swap: fails if HEAD moved
rm -f "$TMPIDX"
```

Two things about this sequence that are easy to get wrong:

- **Resolve `HEAD` once and pass it through, and land with the 4-argument `update-ref`.** A tempting shorthand is `git commit-tree "$TREE" -p HEAD -m "<subject>"` followed by the 2-argument `git update-ref HEAD <new>`. Don't — that resolves `HEAD` a second time, independently, at landing, and the 2-argument form writes whatever value you give it with no check that `HEAD` still points where you think. If a peer commits in the window between building `$TREE` and landing it, that second resolution silently lands your commit on top of a `HEAD` your composed tree never accounted for — and because the peer's commit is still reachable from the branch, nothing about the result looks wrong; the peer's changes are simply gone from the tip your commit describes. The 4-argument form — `git update-ref HEAD "$NEW" "$OLD"` — is a compare-and-swap: it only moves `HEAD` if `HEAD` still equals `$OLD`, and fails loud with a nonzero exit otherwise. **If it fails, stop and rebuild from scratch — re-resolve `$OLD`, redo the private-index staging, recompute `$TREE`, recompose `$NEW` — rather than retrying the same `update-ref`.** The tree you already built was composed against the stale parent; retrying the landing step alone re-lands a commit whose parent does not match reality.
- **`git commit-tree` fires no hooks at all** — not `pre-commit`, not `commit-msg`, and not `prepare-commit-msg`. If your repo's `prepare-commit-msg` hook stamps trailers into every ordinary commit (for example a session or deliverable identifier), a commit made this way will not get them; the plumbing path bypasses the entire hook chain by design. Reproduce whatever the hook would have added directly in the `-m` message (or write the message to a file and pass it via `-F`) before calling `commit-tree`, rather than assuming it will be added for you.

Verified clean on both axes: it neither reads the worktree nor touches the shared index, and it leaves a peer's staged entries and worktree edits exactly as it found them. The agree-case bullet above is unaffected — the ordinary `git add -- <paths> && git commit -- <paths>` remains correct and is still the overwhelmingly common path.

**This recipe uses `commit-tree`, not a plain `git commit`, specifically because a plain `git commit` against a private `GIT_INDEX_FILE` does NOT avoid the shared tree's own pre-commit hook.** A private index isolates staging from the shared *index*, but a plain `git commit` still runs whatever pre-commit hook is wired into the repo, and that hook can restage worktree state — sweeping a live peer's in-flight edit into the commit — in the window between your last verification (`git diff --cached --stat`, against the private index) and the actual write. A verified-correct `git diff --cached --stat` against a temp index is therefore a snapshot, not a guarantee, whenever the commit that follows is a plain `git commit` rather than `commit-tree`: anything the hook does between the check and the write can still widen the commit. This is exactly why the recipe above routes through `commit-tree` (§ "`git commit-tree` fires no hooks at all" two bullets up) rather than a plain `git commit` against the private index — and it is also why the bash guard's own advisory names `ceremony.commit_v2` for unusual staging (partial-hunk, `GIT_INDEX_FILE`): reaching for hand-rolled git plumbing that still ends in a plain `git commit` reopens the hazard the sanctioned recipe exists to close.

**This wanted a tool, not a third prose rule — and now has one.** Requiring an operator to hand-assemble a private index mid-commit was the same failure shape  exists to name: a rule discharged by remembering. The discharge is now `ceremony.commit_v2` (`coordinator_core/git/commit.py` :: `commit_paths`), and it dissolves the horn rather than picking between its sides: it builds the commit's tree from the explicit `paths` it is given (deletions in `deleted_paths`) instead of reading the index at all, so there is no agree-vs-diverge case to compute and no private-index sequence to assemble. Naming a path in `prefer_staged` (or the blanket `prefer_deliberate_stage`) commits that path's STAGED blob instead of its worktree bytes. **The staged blob is read from the shared index; `GIT_INDEX_FILE` is not honored**, so a hunk staged into a private index is invisible to the op. `coordinator-safe-commit` forwards the same choice as `--prefer-staged <path>` and `--prefer-deliberate-stage`. **Prefer the op over hand-rolling the recipe.** Where the op isn't reachable, the recipe above is still correct — it's what the op implements — but "not partial-staging on a shared tree" is not the fallback advice; call the op.

### A pathspec commit re-reads the worktree and silently undoes a staged `git rm --cached`

**Rule.** `git commit -- <path>` commits the WORKTREE state of that path, bypassing the index — which is exactly wrong when the point of your staging was that the index and worktree deliberately disagree. `git rm --cached <file>` untracks a file while leaving it on disk; stage that plus a `.gitignore` entry and commit with a trailing pathspec (`git commit -F <msg> -- .gitignore <file>`), and git re-reads the still-present worktree file, compares it to HEAD, and calls it "modified" rather than "deleted" — recommitting a fresh copy of the exact file the intent was to untrack. There is no error, no non-zero exit, and no test that catches it: `git show --stat` prints a plausible changed-lines count exactly where a deletion belonged, which is actively reassuring rather than merely silent.

**When the index and worktree deliberately disagree for a path — `git rm --cached`, a partial `add -p`, an intent-to-add — do not use a pathspec commit.** Verify the index is empty of foreign staged work (`git diff --cached --name-only`), stage exactly what you want, confirm with `git diff --cached --name-status` (must show `D  <file>`, not `M`), then commit with NO pathspec so git uses the index you built. Verify the untrack afterward with `git ls-files --error-unmatch <file>` — it must exit non-zero; `git show --stat` alone is not sufficient evidence, because it is exactly what let this pass unnoticed. (Caught before it propagated to ten more repos already staged with the same broken recipe.)

### The hunk limit — no commit form protects a peer's live hunk inside a file you name

**Both the trailing pathspec and `ceremony.commit_v2` protect FILES, not hunks.** Each commits the named paths' bytes in full — worktree bytes for the trailing pathspec, staged bytes for `commit_v2` when the path is named in `prefer_staged` — and a peer's uncommitted hunk sitting in one of those same paths ships under your subject either way. The protection that exists is reading the named paths' diff before you commit (§ Committing the Union When Hunk-Isolation Is Unavailable above) plus the claim-holder check — and the claim-holder check cannot see it: a Bash write records no claim (§ Component 2, and "I'm getting a scope warning for a file I touched via Bash" above), so "no other holder" never shows that a file carries only your hunks.

`git add -p` is retired as a recipe on this page: it is interactive, blocked for a dispatched agent, and any hunk it stages is thrown away by both routes this page sanctions (a trailing pathspec re-reads the worktree; a bare commit reads the whole shared index). Build the hunk as a staged blob non-interactively instead: filter the diff to your hunk, `git apply --cached` it into the shared index, and commit it in the same shell call through `ceremony.commit_v2` (or `coordinator-safe-commit --prefer-staged <path>`) with that path named in `prefer_staged`; the shared index is contestable (§ Staged-but-uncommitted index is contestable above), so keep the stage-to-commit gap to one call. The op does not read a private `GIT_INDEX_FILE`; where it isn't reachable, use the private-index recipe above end to end instead. Where the hunks cannot be cleanly separated, use § Committing the Union's dual-credit procedure instead.

**The second question this leaves open — hard-refusing a commit outright when index and worktree disagree — is not answered here.**  already rules the form (`ceremony.commit_v2` dissolves the horn) and the live `OFFER-PATHSPEC-DIVERGENCE` guard is advisory. Whether that advisory becomes a deny is ruling 5, open at authoring — this page names it as owed and does not answer it.

**Hooking the write syscall instead of the tool path is refused, not merely unbuilt.** The harness exposes no write-syscall hook; the claim plane is tool-path by design (§ Component 2, and "I'm getting a scope warning for a file I touched via Bash" above — the mtime fallback that gap would need is retired, because adopting a file on recency is the attribution question  refuses). The consequence at commit time: **a Bash edit records no claim, so its author names it in the pathspec.**

**Never resolve this by widening.** `git add -A` / `git add .` remain hard-denied ('s structural floor stands, unchanged). `git commit -a` / `-am` is prohibited too, but by the scoped-commit *form* (), not by  — and its enforcement is asymmetric: hard-denied for a dispatched agent (`block_subagent_commit`), advisory-only on the EM path, where `_bt_commit_has_sweep_all_flag` excludes the `-a` family from Check 7's index probe and the check falls back to warning on the full staged set. Prohibited-by-doctrine, advisory-only is today's engine state for the `-a` family specifically. Do not read that as settled design: §  below rules Check 7's advisory-only posture a retired premise and states the fix — the engine change is pending, not shipped. This ruling makes scoped committing *safer*, never optional.

**What this supersedes and what it leaves standing.**

- ** is narrowed, not reversed.** Its default form remains correct for the agree-case, which is most commits: the trailing pathspec closes the sibling-staged-entry hazard there, and the `git diff --cached --name-only` check closes it in the diverge-case.
- ** is untouched.** It rules on why the blanket-add hook could skip the warn-first soak gate. It says nothing about commit form. Anything citing  as the source of the *scoped-commit form* is mis-citing it — the form is .
- **FORWARD-B is general, not scoped to automated tooling.** § The trailing pathspec reads the WORKTREE — the hazard fires whether or not a private `GIT_INDEX_FILE` is in play, whether the caller is an automated op or a human staging a partial hunk on the shared index directly. The condition is index/worktree divergence, whoever caused it; the private-index op is one instance, not the boundary.

**Empirical basis.** A real incident in the engine repo: the EM detected the entanglement, unstaged the file, filtered the diff to its own hunk, and `git apply --cached`'d it so the index held exactly the right content — then ran `git commit -m ... -- <paths>` and discarded all of it. Two hunks belonging to a concurrent session landed under the wrong subject. Auto-push had already fired, so the commit was left in place (rewriting shared history is the worse failure) and a cross-repo memo was sent to flag the absorbed hunks.

The detection was correct, the staging was correct, and the commit form threw the work away. That is the signature of a rule whose discharge depends on the operator remembering an unwritten precondition — and the EM in this incident already knew the doctrine and had followed the first two steps of it correctly. Prose recited correctly through the staging step still failed at the commit step; that is why `OFFER-PATHSPEC-DIVERGENCE` (§ The trailing pathspec reads the WORKTREE above) is the load-bearing artifact here, not the written rule. A rule an EM can state and still violate is a candidate for a guard, not for a sharper restatement.

<!-- spec-backlink: run 2026-08-06-14h38, nugget c8-035 -->
**One mechanism spans multiple failure shapes: the trailing pathspec makes git read the worktree, for every attribute of the named paths.** `git commit -- <file>` re-reads the worktree *mode*, silently reverting a staged `100755` (§ Exec-Bit Mechanics below). It also re-reads worktree *content*, both over a private `GIT_INDEX_FILE` (§ The trailing pathspec reads the WORKTREE) and over a hand-staged partial hunk on the shared index.  is stated as a condition on the form, not a per-case exception, precisely because the mechanism is single and general. **§ Exec-Bit Mechanics Option B below reuses this section's private-index mechanism for that reason** — read it once you reach that section rather than re-deriving it.

<!-- spec-backlink: run 2026-08-06-14h38, nugget c8-033 -->
**Live guard for the diverge-case: `OFFER-PATHSPEC-DIVERGENCE`.** The control-plane engine ships a PreToolUse guard that detects index/worktree divergence for the paths a `git commit -- <pathspec>` is about to touch and offers the index-scoped form (the private-`GIT_INDEX_FILE` recipe above) as an alternative — an **advisory offer, not a block**: the operator still chooses the form. This is the operational counterpart to the  ruling above — the guard surfaces the precondition the operator would otherwise have to remember unwritten.

### SC-DR-016 — The deny-from-day-one class is the self-contained oracle, not the command string

**Ratified-by:** PM, 2026-08-01, on an ask raised from the control-plane engine side. Generalizes
's class; does not weaken  for its own domain.

**Decision.** A guard may ship in deny-mode from day one, bypassing the  / Phase-5
warn-first soak gate, iff its **oracle is self-contained** — the deny predicate is evaluated
purely over content that the write or the commit itself carries, with **no live state
consulted** — and 's criteria (2) *no per-session state computation* and (3) *zero
documented legitimate use outside an override path* hold unchanged.

"Live state" means anything the guard has to go outside its own payload to read: the working
tree, the git index, prior commits, sibling records, `touched.txt`, session registries, the
clock, the network. A guard that only inspects the bytes it was handed cannot be wrong about
what it was handed.

**Why this is the real line.** 's soak gate exists to bound an empirically-unknown
false-positive rate. A self-contained oracle's FP rate is ≈0 *by construction*, because the
evidence and the subject are the same object — nothing can drift between reading the evidence
and applying the verdict. A live-state oracle's FP rate is unknown by construction, because the
state it reads can change independently of the thing it is judging. That is the property
's criterion (1) was gesturing at; "literal match on the Bash command string" is one
instance of a self-contained oracle, not the class.

The engine had already reached this conclusion in code without a doctrinal home:
`coordinator_core/bash_guards/commit_tripwires.py` (Check 12 commentary) reasons that Check 12
may hard-deny because "its oracle is a pure set-diff over this commit's own staged content —
false-positive rate is ~0 by construction," while a check whose oracle is "a live git-state
comparison (two `git diff` invocations) with real false-positive surface" is "exactly what
's warn-first soak gate exists for." This record ratifies that reasoning as doctrine.

**Condition of ratification — the escape hatch is not optional.** A guard shipping deny-from-
day-one under this record must mint a public override env var and register it in the
guard-override-keys reference table in the same change. 's criterion (3) is *defined*
in terms of an override path; a deny with no hatch does not satisfy it and does not qualify here.
Shipping without one is a design decision that needs its own ruling, never a silent omission.

**Qualifying example.** The roadmap-baton required-graph-fields write guard
(`_cf_spinoff_roadmap_requires_graph`). It parses the frontmatter the write itself carries and
branches on `kind == roadmap-baton` → require `roadmap_id`, `stub_id`, `wave`, `blocks`,
`blocked_by`. That is structural interpretation, so it fails 's criterion (1) as
written, but the entire oracle is the payload — no live state. Empirical support at
ratification: 64 roadmap-baton records across the engine and doctrine planes, zero missing any
of the five; no two-phase authoring flow to break (every writer scaffolds complete in one shot
or amends an already-complete record); blast radius two test assertions, both encoding the
advisory contract being changed. Ships deny with `COORDINATOR_OVERRIDE_ROADMAP_GRAPH_FIELDS` as
its hatch.

**Non-qualifying counter-example.** A guard that compares the staged tree against `HEAD`, or
that resolves whether a sibling record already exists on disk, reads live state — its verdict
depends on facts that can change between two runs over the identical write. Soak gate applies,
under .

**What this does not do.** It does not amend  for live-state oracles, which remain
soak-gated. It does not touch  or the scoped-commit form. And it does not license a
guard to *interpret* content freely: criteria (2) and (3) still bind, so a self-contained oracle
that varies its verdict by session, or that would deny a documented legitimate use with no
override path, is still soak-gated.

---

### H21 — Orphaned `.git/index.lock` survives commits under concurrent-EM (Git-for-Windows)

*Relocated from `concurrent-em-hazards.md`.*

**Symptom.** A `.git/index.lock` file (~the size of a full index copy) outlives the `git` process that created it; subsequent commits from *other* processes succeed via fresh lock cycles, but a later commit in the *same* worktree fails with `fatal: Unable to create '.../.git/index.lock': File exists.` A `.git/objects/maintenance.lock` is often co-present.

**Trap — this is NOT coordinator code.** `coordinator-auto-push` only runs `git push` (never touches the index); `coordinator-safe-commit`'s session lock is `.overlap-gate.lock` (PID-stamped, self-reaping), never `index.lock`, and it commits via plain foreground git. The real mechanism is a Windows file-sharing artifact: a foreground `git add`/`git commit` writes a full index copy to `index.lock`, then the final `rename(index.lock → index)`/unlink fails with a sharing violation because another process holds a handle on `index` — a concurrent session's `git`, antivirus/Defender, the search indexer, or **git's own *detached* auto-maintenance child** (`gc.autoDetach` defaults true; the co-present `maintenance.lock` is its fingerprint). The commit's objects+ref are already durable, so the commit "succeeds" while the orphan lock survives. `index.lock` carries no holder PID, so liveness cannot be read from the lock itself.

**Rule — three-leg fix, all shipping to every coordinator install:**

1. **Production-elimination:** `gc.auto 0` (set by `coordinator-configure-git`, asserted per-repo at `/repo-setup` § 3f.5 and `coordinator/commands/install.md` — per-repo by design per the per-key scope ruling recorded below, not globalized). No auto-gc at all — neither a detached child to orphan the lock nor a foreground repack a killed session can abandon half-written. `coordinator-configure-git` is a Python trampoline onto `coordinator_core.ops` in the engine repo.

   Ending auto-gc ends automatic repacking too, so two legs replace it:
   - **Repacking:** a ceremony-triggered `git maintenance run --task=<...>` call (`maintenance.strategy=incremental`, `maintenance.auto=false`, `maintenance.prefetch.enabled=false` — set directly, never via `git maintenance register`/`start`; the prefetch key matters because a schedule cascades across every tier, so no tier choice escapes a network-fetching prefetch task once one runs — see `coordinator/docs/wiki/coordinator-tripwires/git-maintenance-runs-at-ceremonies-never-on-a-scheduler.md`) at six ceremony commands: hourly-shaped `commit-graph` at `update-docs`/`distill`, daily `incremental-repack` at `workday-start`/`workday-complete`, weekly (superset, also runs daily+hourly) at `workweek-start`/`workweek-complete`. Advisory — a non-zero exit is reported and the ceremony continues. `incremental-repack` at a ceremony is still a foreground child of a killable session and can still leave a `.tmp` body — the class is bounded by the pack reaper below, not ended by this config.
   - **Weekly prune, and it runs FIRST:** the weekly-tier call also runs `git prune --expire=<age>` (never `git gc --prune=<age>` — that form is a 10,068 ms / 9-proc call, and reads as the obvious choice but is the wrong one) to drop unreachable objects, which `gc.auto 0` would otherwise let accumulate forever under the incremental strategy. **Sequence the prune BEFORE the `--schedule=weekly` call, never after.** Weekly runs `loose-objects`, which packs loose objects without regard to reachability, and `git prune` only ever removes *loose* ones — so a prune sequenced after the packer finds nothing left to remove and the garbage is now permanent. Measured on git 2.55.0.windows.5: an unreachable blob written with `hash-object -w` survives `git prune --expire=now` after a weekly run (it has been moved into `objects/pack/loose-<sha>.pack`, where `git cat-file -e` still finds it); with the prune sequenced first, the same blob is gone and the weekly run has nothing to pack. Prune-after-weekly is not a slower cleanup, it is no cleanup. This prune leg is bound by the same defer-on-index-lock predicate as the reapers below — under a held index, both `git prune` and `git gc --prune=now` return rc=128, so a supervised run must not assume a free index.

2. **Self-heal — `coordinator-reap-stale-locks`, in the engine repo's tree** (`coordinator/bin/coordinator-reap-stale-locks.{py,cmd,ps1}`, not local to the doctrine repo). Removes an orphaned `index.lock`/`next-index-*.lock`/`maintenance.lock` ONLY when both aged (≥120s; maintenance ≥600s) AND stable across a re-sample (no active writer), as a pre-op self-heal inside `coordinator-safe-commit` (fail-open). **Locks only — it never reaps pack bodies.** It is the commit pre-flight, called in-process by `coordinator_core/lock_preflight.py`, and its stability gate is a serial `time.sleep` per candidate; a glob over `objects/pack` there would pay one 2s window per orphan (~10s for five) on the hottest path in the repo, and would falsify the module's own Purpose/closed-lock-set/bash-parity/`GENERATES = []` contracts and its rc-2 "a live commit may be in progress" signal.

   Manual recovery: `tasklist`/`pgrep` to confirm no live git, then `rm -f .git/index.lock .git/next-index-*.lock .git/objects/maintenance.lock`.

3. **Pack reaping — `sweep_orphan_packs()` in the engine repo's `coordinator_core/ops/git_maintenance.py`**, beside the maintenance door that is its only caller (an earlier draft put it in a sibling `reap_orphan_packs.py`; a review removed the third module, since the argument against extending `reap_stale_locks` was never an argument for a new file). It reuses the age-and-stability gate's *semantics* by importing that module's sampling primitives and env-knob readers, and deliberately does NOT call `stale_and_stable` itself: that function's sample/wait/re-sample cycle is per-call and therefore per-file, so N orphans would cost N windows — the exact cost the batching exists to avoid. `reap_stale_locks.py` is untouched, contract and all. Reaps orphaned `.tmp-<pid>-pack-*.pack` bodies left by a killed foreground repack, a class `git gc` never reaps (a planted 30-day-old `.tmp-99999-pack-deadbeef.pack` survives `git gc --prune=now` unchanged on git 2.55.0.windows.5) — a net-new cleanup, not a replacement for one `gc.auto 0` removed. It runs on the **weekly tier of the `git.maintenance` op**, beside the `git prune`, so both garbage classes sit behind one ceremony entrypoint; with `gc.auto 0` the producer of orphan packs is gone, so weekly is amply timely. It samples the whole candidate set once, waits ONE stability window, re-samples, unlinks — never a window per file.

### H22 — Phantom-dirty index under concurrent-EM (Git-for-Windows + NTFS)

**Symptom.** `git status` reports a large set of tracked files as modified that have no real content change; `git update-index --refresh` (even `--really-refresh`) does not clear them, and the racy-entry count can *grow* mid-refresh (e.g. 3181→3183) as other sessions touch the index.

**Trap.** Git-for-Windows writes nanosecond mtimes into `.git/index`, but NTFS reports them back at coarser precision, so on every stat the recorded and observed mtimes differ and the entry is flagged "racy." The default `core.checkStat` also compares `ctime/ino/dev`, which are likewise unstable across the NTFS round-trip. Concurrent EM sessions continuously rewriting the shared `.git/index` re-arm the racy flag faster than any single refresh can clear it — a refresh-clobber loop that no amount of `--refresh` escapes.

**Rule.** `core.checkStat minimal` — compares only `mtime+size` (both stable across the NTFS round-trip), dropping the unstable fields. Set by `coordinator-configure-git` alongside the H21 keys, so it self-heals per-repo via `/repo-setup` § 3f.5 and `coordinator/commands/install.md`. Unlike `gc.auto 0` (which we keep per-repo), `core.checkStat minimal` is benign and content-neutral on every platform and the phantom-dirty pattern affects *any* repo on Git-for-Windows + NTFS, so `/setup` **also** sets it as the machine-wide default (`git config --global core.checkStat minimal`) — covering every current and future repo, coordinator-managed or not. Manual one-off: `git config --global core.checkStat minimal`. **Does not cure H23** — that phantom is a *size* mismatch, which even `minimal` compares.

### H23 — EOL phantom-dirty index: stale line-ending blob size flags content-equal files (Git-for-Windows)

**Symptom.** `git status` perpetually flags files as ` M` that `git diff` and `git diff --cached` both report as having nothing to commit. Forensics on one file: HEAD blob and index blob are byte-identical (e.g. both 41313 B, LF), but the recorded stat size differs from the worktree (e.g. worktree 42218 B, CRLF) — or the mirror image (worktree LF 5115 B, index CRLF 5218 B, HEAD LF). The count can run into the thousands and grow as siblings commit. `core.checkStat minimal` does **not** fix it (size is compared even by `minimal`); `git update-index --refresh` does **not** fix it (the size genuinely differs).

**Trap.** This is a *pending line-ending renormalization that lives only in the index*. `git diff`/`git diff --cached` renormalize-then-hash, so they correctly see the content as equal and report empty. But `git status` uses the recorded blob *size* as a stat shortcut, and the EOL round-trip changes the size — so the file is flagged forever. The naïve fix `git add --renormalize .` is **forbidden under concurrent-EM**: it re-stages every modified file's *current* worktree content, absorbing siblings' live uncommitted edits into the next commit and clobbering a sibling's mid-commit staged blob (the exact absorption hazard the doctrine bans).

**Rule — `coordinator-renormalize-index`.** Because each phantom's content already renormalizes-equal to the index/HEAD, a plain `git add <path>` refreshes only the stat-cache and stages **nothing committable** — no commit needed. The tool refreshes ONLY the phantom set, computed as `(git ls-files -m) MINUS (git diff --name-only) MINUS deleted-in-worktree` = stat-modified minus real worktree-vs-index content diffs minus deletions. This excludes every genuine worktree edit AND any path a sibling has staged (index≠HEAD with a differing worktree). **Residual race (honest scope, not "by construction impossible"):** the set is a snapshot and the `git add` fires later, so a sibling overwriting a phantom path in that window could be staged; we shrink the window to near-zero by re-confirming against a fresh `git diff` immediately before staging, and the worst case is bounded — the sweep only ever `git add`s, never commits, so an absorbed edit sits merely *staged* (visible, recoverable) and is caught downstream by `coordinator-safe-commit`'s touched-files filter before it can enter a commit. **Safe on a live shared tree at any time.** Hardening: a real `git diff` *failure* (not empty) aborts loudly rather than treating all paths as phantoms; deleted-in-worktree paths are excluded (a `git add` there would stage a deletion); `--ignore-errors` keeps one poison path from sinking the batch; and the write is deferred if a live `index.lock` is present (no added contention vs § H21). Requires bash 4+ (associative arrays) — `#!/usr/bin/env bash` prefers a modern bash, and it no-ops cleanly on older shells (e.g. macOS stock /bin/bash 3.2), where the NTFS phantom does not arise anyway. It is invokable on demand and used in test coverage; the former SessionStart-hook caller (`session-init.sh`) is gone as part of the hook full-kill (see `coordinator/hooks/hooks.json` and `coordinator/hooks/scripts/project-orientation.py:9-16`), so `coordinator-renormalize-index` currently has no automatic per-session caller — it is manual/test-only. The session terminators' (`/workstream-complete`, `/handoff`, `/workday-complete`, and `quick-wrap` — see `ceremony-calibration.md` § Session terminators) dirty-tree gates only carry a one-line *recognition* clause treating a content-equal ` M` file as benign (never a case-(c) orphan) as a backstop for phantoms that appear mid-session. `--check` reports the phantom count without writing the index. `coordinator-renormalize-index` is now a Python trampoline onto `coordinator_core.ops` in the engine repo. The heavier repo-wide cure — `git add --renormalize . && commit` — fixes it for *all* clones at once but must run on a quiet tree (no live sibling edits); prevention is a consistent `.gitattributes` (`* text=auto`) so the index never re-acquires an EOL-stale blob.
