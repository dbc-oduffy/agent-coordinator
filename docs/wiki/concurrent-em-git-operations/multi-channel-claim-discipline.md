---
title: Multi-Channel Claim Discipline
status: active
kind: doctrine-wiki
created: 2026-06-14
provenance: example-game-workbench-repo state/lessons.md L35 (2026-06-14)
---

# Multi-Channel Claim Discipline

*Channel-scoping is one instance of a wider rule about absence claims — see § Generalization below.*

Cross-cutting infrastructure problems usually live on more than one channel — Python, TypeScript, shell, native code, CI, docs. A changelog claim like *"X is suppressed/fixed/done"* that names a *feature* without enumerating *channels* over-claims coverage at the language-agnostic altitude: readers reasonably infer the residue doesn't exist, when in fact one or more channels were never addressed. The discipline below scopes claims by channel, makes residue visible, and prevents the next reader from inheriting a false-coverage handoff.

## Rule

When claiming that a cross-cutting infrastructure problem is *fixed / suppressed / done* in a changelog, release note, completion entry, or handoff: **scope the claim by CHANNEL, not by FEATURE name.** Enumerate every channel the problem can manifest on and either (a) name it as covered with a `file:line` or commit reference, or (b) name it as explicit-deferred. Silent residue on an unnamed channel is the failure mode.

## Case — console-popup suppression (example-game-workbench-repo)

A daily-changelog claimed *"Windows console-popup suppression — 4 deployment roots."* Audit found:

- 240 unsuppressed `.sh` python/node spawns in the example-game-repo repo
- 10 more in agent-coordinator
- No `spawn-hidden.sh` helper, no shell-spawn annotation doctrine

The changelog framing was *true for the channel it named* — Python `CREATE_NO_WINDOW` and TS `windowsHide` were genuinely landed. But "console popup" is a *language-agnostic symptom*: it has three channels (Python subprocess, TS child_process, shell-spawn), and only two were addressed. The shell channel was unaddressed and invisible to readers who took the changelog at face value. The 230-site retro-fit shipped as Waves 2-5 of a separate workstream (`2026-06-14_115639_example_game_repo-shell-channel-console-flash-suppression.md` under `state/handoffs/`). (case: example-game-workbench-repo)

## Discipline

At fix-time, enumerate the channels for any cross-cutting infrastructure claim. The general failure mode is *N-1 channels solved, framed as solved-period because the residue is invisible to the team that fixed the named channels.* A few channel taxonomies that recur:

| Symptom | Channels |
|---|---|
| Console popup on Windows | Python subprocess (`CREATE_NO_WINDOW`); TS / Node (`windowsHide`); shell-spawn (the engine repo's `coordinator/lib/spawn-hidden.sh` / `start /b`) |
| CRLF normalization | `.gitattributes` rule; existing-tree `git add --renormalize`; editor config; CI checkout flag |
| Path resolution for sibling repos | Python helper; shell `$REPO_*` env vars; PowerShell `$env:REPO_*` |
| "All hooks fail-loud on missing dep" | PostToolUse hooks; PreToolUse hooks; SessionStart hooks; pipeline hooks |
| Secrets redaction | Logs; error messages; telemetry; crash reports; agent transcripts |

**Format for the claim:**

```
console-popup suppression — channels: Python ✓ (CREATE_NO_WINDOW, commit <sha>);
TS ✓ (windowsHide, commit <sha>); shell ✗ (deferred to <handoff-path>)
```

The explicit ✗-with-pointer is what prevents the next reader from inheriting a false-coverage handoff.

## Generalization — this is one instance of a wider rule

Channel-scoping is a special case of a broader rule about absence claims: **bound every absence claim by the space you searched. Never qualify a claim you can witness.** A search that found nothing is evidence about the space searched, not about the world — "no channel X in the two files I read" is a finding; "channel X is done" is not a claim that finding licenses.

**Why:** a positive claim is licensed by a witness and is sound at any probe size. A negative claim has no witness and is licensed only over the space actually searched — no amount of additional searching converts a bounded finding into an unbounded claim. This is why "check harder" underperforms as doctrine for absence claims.

**Hedging boundary (the rule's main failure mode):** hedging qualifies a claim you hold a witness for; scoping bounds a claim whose only evidence is a search that found nothing. Bound by search space, not confidence — "I checked these three directories" is scoping, "it may be the case that" is hedging. A positive claim never gets a qualifier **once you hold the witness** — but see § The fourth quadrant below: that clause is a licence only after the witness is in hand, and it has been read as a licence to skip acquiring one.

**A failed search never overrides a positive report.** The reporter held a witness; the searcher held an empty grep — not symmetric evidence.

## The fourth quadrant — a positive claim whose witness is in the peer's tree

The rule above splits claims on one axis (positive vs. absence). There is a second axis — **where the truth-condition lives** — and crossing them gives four quadrants, not two. Three are handled. The fourth is the one that ships false claims:

| | Witness in *my* tree | Witness in *their* tree |
|---|---|---|
| **Positive claim** | assert it — the witness carries the scope | **← the unhandled quadrant** |
| **Absence claim** | bound by the space searched | bound by the space searched |

**The rule for the fourth quadrant: locate the witness before asserting, not after being corrected.** A positive claim about a fleet seam is licensed by a witness *wherever that witness lives*. If it lives on a peer's disk, read the peer's disk and cite it — `file:line` plus the branch or commit you read it at. If you cannot read it, the sentence is an **ask**, not an assertion; send it as a question.

**Why this quadrant is invisible: the grammatical subject and the truth-condition come apart.** "Our Example-Studio content routes through their ledger" has *our* data as its subject, so it reads as a claim about us — but nothing in it is decidable from our tree. The heuristic everyone actually runs is *"am I talking about their repo?"*, which keys on the subject. When subject and truth-condition diverge, the heuristic fires clean and the claim is still unwitnessed.

**Tell — verbs of custody and direction.** `--seed`, `project`, `land`, `publish`, `route`, `cross into`, `write into`, `hand off to`. Each *sounds* like a transfer whose destination you own, and frequently the destination-side fact is the peer's. Any sentence carrying one is a fourth-quadrant candidate: find the witness.

**Peer trees are readable — this is a detection problem, not an access problem.** Fleet repos are co-located on this machine; `git -C <peer> …`, grep, and a direct file read all work, and the cost of checking is seconds. More access changes nothing, because access was never the constraint. The entire cost sits in *noticing that a check is owed*.

**A disclosure is not a discharge.** "We have not inspected your tree and assert nothing about it," attached to a memo that then asserts things about their tree, converts *"I should check this"* into *"I have disclosed that I didn't"* — honest, and useless. Where the passive form is the only honest option, escalate it to an explicit ask the receiver can answer (*"does X still hold on your side?"*) rather than a notice they can only absorb. A scope note that fronts a fourth-quadrant claim is a signal to go read, not a licence to ship.

**Stale frontmatter reads exactly like a current fact.** A plan's `branch:` field records where it was *authored*, not the peer's current checkout; the same slippage applies to any dated field quoted as present-tense state. Resolve it live (`git -C <peer> rev-parse --abbrev-ref HEAD`) before citing it.

**Cases (`cross-repo/archive/2026-07-27-example-cockpit-repo-em-positive-claims-about-a-peer-tree-have-no-witness.md`):** four fourth-quadrant claims on one seam inside about an hour, between cockpit and project-rag — a safety premise about the peer's routing, a custody claim about which repo's store `--seed` writes into (which had reached seven code sites including two operator-facing strings before correction), a "prose is the only channel between our repos" claim made by an EM who had grepped the peer's tree four times that hour, and a fourth caught pre-send by one `git -C`. Every one was seconds from verification; none was caught by review.

**Cases:**

- MSYS `ssh.exe` absence — a sibling repo claimed "no MSYS `ssh.exe` on this machine" after checking one directory; five exist (`bash-on-windows-gotchas.md` § Superseded claim).
- Guard-regex "doesn't hold up" — the EM tested a regex in one guard file, found no match, and told the PM a subagent's bug report "doesn't hold up"; wrong file, the report was correct.
- "You've de-bashed" — the EM verified two files were Python and told a sibling repo "you've de-bashed"; 516 `.sh` files were tracked at HEAD, 29 touched that same day.

## A delegated absence-claim is still yours

§ Generalization binds an absence claim to the space **you** searched — but the rule does not obviously fire when someone else did the searching. A dispatched agent reports "X exists nowhere in the fleet" and the dispatcher treats that conclusion as inherited fact rather than as a bounded finding it now owns, because from where it sits the searching already happened. A subagent's *positive* claims get checked as a matter of course — a cited `file:line` either says what was claimed or it does not — but an absence claim presents no such surface: there is nothing to open, so nothing prompts the check.

Before a subagent's absence claim is used to correct a citation, close an item, retract a record, or assert anything to a peer repo: re-run the search yourself and widen it by one axis the agent plausibly missed — sibling directories (inbox vs. archive vs. sent), the peer tree as well as this one, git history as well as the working tree, alternate names for the same capability. A subagent's search that misses `cross-repo/archive/` versus `cross-repo/inbox/` can replace a correct citation with an unrelated memo's filename — and the same gap can produce a second false absence claim to a peer repo shortly after the first is caught, because catching one instance does not by itself widen the search habit.

## Your own tree needs the same discipline

The fourth-quadrant rule above is well-drilled for absence claims about the **receiver's** tree — read their disk, name the scope searched. There is no equivalent reflex for an absence claim about **your own** tree, and in a multi-session repo your own tree is exactly as unread as theirs: a concurrent session ships code you never see. Before writing "we have not built X" about your own repo, grep for X rather than trusting the plan or your own last read of it.

## "Verified green" names the command that produced it

A plan or commit claiming verification is only as trustworthy as the command a reader can re-run. "Verified green" as prose, with no command named, is unfalsifiable — one case evaluated a fix's declared semantics against two roots in a throwaway snippet, recorded it as PASS in an audit table, and never ran the repo's own suite; the suite would have caught a pinned-path test the fix left red, and a second implementation of the same check elsewhere in the codebase that the manifest-only fix never touched. Each of the false assertions would have fallen to one command. Name the exact command and its result ("`python3 dev.py test tests` — 2884 passed, 9 skipped") so a reader can re-run it and a reviewer can see instantly what was **not** run. A declaration-only change to a config/manifest is not green until the code paths that independently reimplement that declaration have been grepped — a field and the code reading it are two sites, not one.

## Verify peer-consumer behaviour in the peer's tree, not in our docs about the peer

Docs describing what a downstream consumer does with our output go stale silently, because the peer changes their code without touching our description of it. One case: a staff-eng review raised a CRITICAL finding sourced from this repo's own docs describing a peer's ingest behaviour, noting the peer's actual source "was not on disk" — it was, checked out alongside this repo, and the peer had landed more lenient behaviour the day before that made the finding moot. A second case the same fleet, same week: three separate claims about a different sibling's behaviour — all taken from our documentation about them, all wrong, all settled in under two minutes once their actual source was read. Treat any claim about peer-consumer behaviour — including a staff reviewer's — as a hypothesis until read in the peer's source, not in our notes about it.

## A peer's own number is still a claim

The rule above (verify in the peer's tree) has a sharper corollary: a figure a peer reports about **their own** repo is not exempt from verification, and a count derived from diffing generated files is the shape most likely to be inflated. One case: a peer reported that all 30 shared schemas differed between two versions of a vendored contract; carried into a plan as a committed premise without measuring, it was false — 26 of 31 files were byte-identical once a per-release version stamp was normalized out, and only 5 genuinely differed. The wrong number was load-bearing: it is what made both repos treat a small crossing as an unscoped major change. Any generated-file diff count reported by a peer (or produced locally) needs the release-stamp / timestamp / build-id fields normalized out before the count is trusted.

## An empty section is rendering, not absence

A tool that prints its section headings unconditionally — with or without rows under them — makes an empty section look identical to a genuine absence finding. One case: a CLI's `--list-receivers` output always prints its section heading even with zero rows; an empty section under it was read as "this peer is not addressable," asserted to the PM, and a memo shipped to the wrong destination carrying that claim in its routing note. A single `--dry-run` on the actual target showed it resolving fine. This is the tool-output variant of the absence-claim rule above: an absence claim is the one that most needs a positive probe, because its evidence is the *lack* of a signal — and a lack of signal is exactly what a rendering quirk, a permission boundary, or a stale registry also produces.

## When to invoke

- Writing a changelog entry for an infrastructure fix that crosses language/runtime boundaries.
- Drafting a release note or completion entry for a cross-cutting suppression / migration / contract change.
- Closing a workstream where the named symptom is observable in more than one runtime.
- Reviewing a peer's changelog claim that names a *feature* (console popup, secret redaction, path normalization) without naming *channels* — flag and request the channel breakdown.
- Drafting any cross-repo memo, decision record, or contract note that asserts where data, custody, or control flow *goes* — check § The fourth quadrant before sending, and read the peer's tree rather than disclosing that you didn't.

## Related

- [`completion-log-release-loop.md`](../release-and-distribution/completion-log-release-loop.md) — completion entries are the canonical surface where channel-scoped claims land for downstream readers.

### H34 — engine `wsc_commit` dirty-tree gate wedges on concurrent-EM peer files

*Relocated from `concurrent-em-hazards.md`.*

**Symptom.** `wsc_commit` refuses to stage / exits non-zero (observed exit 3) because the tree carries unattributable files — 99 from concurrent sessions in one case — even though your own explicit `wsc_paths` staging is clean. The op's *archival* phase (handoff archive, claim release) may still run, leaving the ceremony half-done.

**Trap.** `wsc_commit` runs its dirty-tree gate over the WHOLE working tree, not the session-attributable subset. On a shared branch, an unattributable-peer-files tree is the ROUTINE state, so the gate's commit phase is effectively unusable under concurrency — the gate condition IS the normal condition.

**Rule.** Don't fight the gate. Finish the gate-blocked tail manually with explicit-path commits (concurrent-EM-safe by design): `coordinator-complete-entry.py` for the completion entry, the handoff shipped-stamp, then `git add -- <wsc_paths> && git commit -- <wsc_paths>` (agree-case form; see H3's disagree-case caveat). Also raise `CC_INVOKE_TIMEOUT_SECS` — the `cc_invoke` default 10s is too short for `wsc_commit`'s commit+push tail, and the op completes server-side while the client reports "engine timeout after 10s", which the three-state fallback classifies as a case-(b) HALT. Before treating a `wsc_commit` timeout as a genuine halt, `git log` for the landed ceremony commit (subject matches the commit subject) and check `archive/completed/` for the completion entry — the ceremony may already have finished. Only then re-invoke, idempotently, with `CC_INVOKE_TIMEOUT_SECS>=120` to finish any real tail. The proper fix is the engine repo's: scope the dirty-tree gate to session-attributable paths, or make it advisory when explicit `wsc_paths` staging succeeds.

**`wsc_commit`'s completion-entry skeleton, once committed on a false timeout, blocks its own residue-fill forever on idempotent re-invoke.** If the false 10s timeout above already landed a SKELETON completion entry before you notice, a later idempotent re-invoke sees the entry exists and skips residue-fill / lesson-write / commits-reconcile permanently — the placeholder body persists rather than getting filled. Recover by hand-filling the entry, the lesson, and the claim-release rather than re-invoking. Separately, passing `b_adjudication` to `wsc_commit` triggers `coordinator-write-review-trail.sh`, which requires `sha_range`/`reviewer`/`scope` (`session`|`chain`)/`verdict` (lowercase)/`diff_loc` — but the op strips `b_adjudication` down to `{verdict, notes}` before it reaches the script and cannot source the rest. Write the review trail out-of-band via `coordinator-write-review-trail.sh` directly, then re-invoke `wsc_commit` with `b_adjudication` omitted.

### H36 — Shared unscoped tempfile collides with a concurrent EM running the same ceremony

*Relocated from `concurrent-em-hazards.md`.*

**Symptom.** A two-phase op driven across separate Bash calls (e.g. `wsc_resolve` → `wsc_commit`) reads back the WRONG state: `wsc_resolve` reported single-session, but the saved file later shows `chain-terminal` with a foreign `consumed_handoff` — and the commit then fails trying to archive a handoff you never consumed.

**Trap.** A shared tempfile name like `$TMPDIR/wsc_resolve_out.json` is a single global path, not session-scoped. A concurrent EM running the SAME ceremony in the shared tree clobbers it between your two Bash calls, so you feed the PEER's resolved_state (their chain-terminal, their consumed_handoff) into your commit. Same shared-global-ref hazard as the stash traps (H7), applied to intermediate op state.

**Rule.** Scope every cross-call temp path by session id — `$TMPDIR/wsc-$SID-resolve.json` — or, better, pipe the resolve output directly into the commit invoke in ONE bash block so no intermediate file exists to collide. (Also observed: `wsc_commit` is not cleanly idempotent after a partial failure — `cs_archive` re-runs as exit 1 'already archived' and each retry lands another ceremony commit; flag to the op owner.)

### H37 — Workstream-complete auto-scoping over-scopes on a shared branch (raw commit range + Session-Id grep)

**Symptom.** The review partition and auto-sourced `diff_loc` / `sha_range` balloon far past what you actually shipped — one case reported `diff_loc` 968 against ~10 authored lines — over-mandating the code-review partition.

**Trap.** Two independent over-scoping sources on a shared concurrent-EM branch:

- The B-wave brightline (`diff_loc`, `slice_count`, `partition_boundaries` from `wsc_resolve`) is derived from the raw `HEAD~N..HEAD` commit range, which folds in unrelated sibling commits.
- `git log --grep 'Session-Id: <sid>'` matches commits that merely *reference* your sid in their body (handoff / pickup cross-refs), not only commits your session authored.

**Rule.** Scope the code-review slices to the workstream's OWN file set — `git diff <base>..HEAD -- <workstream-files>` — and treat `slice_count` as an upper bound to right-size, not a floor. Verify authorship on the tip commits (`%B` trailer) and use the explicit `review_trail` override scoped to your own commits rather than the sid-grep auto-source. Composes with H10 (path-filtered `git status` lies) — both are "the auto-scoping oracle over-counts under concurrency."

**The mis-size can be invisible in the outcome, which is not evidence it didn't happen.** One occurrence swept in WS1-1b, WS2-2a, a snapshot-identity workstream, a scheduled-emit driver, a decision record, and memo traffic — including another session's own workstream-complete — yet the partition-mandatory verdict was still correct on the raw (inflated) commit count. Check the scoping even when the final verdict looks right; a brightline that happens to agree with the wrong input is luck, not evidence the input was fine.

---

### H38 — A hand-released orphan claim can hit a LIVE executing session's in-flight handoff (stale heartbeat)

**Symptom.** An execution handoff is re-parked to `ready_to_fire` with 'holder dead' while that session is actively executing and committing the plan.

**Trap.** The liveness check (`live_session_ids(cwd)`) omitted the live session because its heartbeat was stale / unregistered at release time — a long backgrounded Workflow wave can outrun the heartbeat's freshness window. The handoff then reads as an orphan, and `archive-stamp-cli unclaim-handoff` releases its claim (`status: active`, `deployment_state: ready_to_fire`, `claimed_by`/`claimed_at` stripped — the vocabulary rename from `consumed_by`/`consumed_at` has landed on the write path; the on-disk corpus is mixed, so a dual-read fallback to the legacy names still applies — a `park_note:` recording the release), exposing the workstream to duplicate pickup.

**Rule.** This is a break-class liveness-detection gap, not paranoia. A release does not flip the handoff to `abandoned` — a released claim is recoverable (the handoff and its work are not destroyed; the same session can simply re-consume it) — but the exposure to a duplicate picker-upper starting a second execution of the same handoff is unchanged. In the observed case no duplicate execution occurred ONLY because the plan-execution claim (`cs_claim_plan`) stayed held AND a git-log-by-chunk-id reconcile would have stood down a picker-upper — defense-in-depth (plan-claim + reconcile) is load-bearing, not belt-and-suspenders. Do not release on a single orphan verdict; the real fix is ensuring Claude Code sessions maintain a fresh-enough `live_session_ids(cwd)` heartbeat during long backgrounded Workflow waves. Composes with the CLAUDE.md `RAW-PID-LIVENESS` rule (liveness is `session_live`/`live_session_ids`/`claim_holder_live` only, never a stored pid; the bash names `cs_live_session_ids`/`cs_claim_holder_live` are retired).

### H39 — A benign concurrent fleet-automation commit relocates your plan/doc — not corruption

**Symptom.** During `/execute-plan` Phase 4, moments after you stamp a plan `status: implemented`, a `BASE..HEAD` diff shows the plan as a large deletion at `docs/plans/<plan>.md` and `ls` reports 'no such file'.

**Trap.** Stamping `status: implemented` makes the plan terminal; a concurrent fleet-automation commit then moves it to `archive/specs/YYYY-MM/` — a legitimate, expected relocation that reads as data loss from your side of the tree. Do not attribute the move to a named op without checking that op has a live occasioned call site: `fleet.archive_completed_plans` was killed and rebuilt and currently has none, so it is not what moved your plan.

**Rule.** Before treating a post-stamp missing-plan as corruption, check `archive/specs/` for the relocated file. This is benign auto-archival — the same "concurrent automation touched your surface, not contamination" shape as H15 (concurrent `/update-docs` pre-populates archive / orientation entries). Disk and `git log --follow -- <path>` are authoritative; a bare deletion in a scoped diff is not proof of loss.

### H40 — A shared non-git advisory-state file raced by concurrent hook fires is the wrong shape — use a per-session cursor

**Symptom.** A hook on a high-frequency event (`Stop`, `UserPromptSubmit`, `PostToolUse`) needs to surface a durable, backlog-bearing signal exactly once. A single shared state file (a "surfaced" flag, a last-seen marker) written by that hook is exposed to the same concurrent-EM race as any other shared-tree mutable state — two sessions' hook invocations can interleave reads and writes of the one file, so one session's fire clears or advances state a sibling session hasn't seen surfaced yet, or both fire redundantly on the same backlog.

**Trap.** This is not a hypothetical — this repo has now hit the shape twice. `_check_push_failures()` (`runtime-tripwire-em-check.py`) needed exactly-once surfacing of newly-grown `.git/push-failures.log` content across every `Stop`/`UserPromptSubmit`/`PostToolUse` fire in a session; the zero-tool-use subagent detector's Stage-2 surfacer needed the same exactly-once guarantee for its own durable detection records. A shared engine-side or single-file "surfaced" flag would need locking, an atomicity ask, or a cross-session protocol to be race-free under concurrent EMs — exactly the coordination cost this repo's shared-tree model exists to avoid paying per-feature.

**Rule.** The standing answer is **per-session state placement, not a shared mutable flag**: a byte-offset cursor (or equivalent sentinel) at a session-scoped path — `.git/coordinator-sessions/<session_id>/<name>-cursor.txt` — read and advanced only by that session's own hook invocations. Two concurrent sessions each own their own cursor file, so there is nothing to coordinate: no locking, no atomicity ask, no cross-session protocol, because the two sessions never touch the same file. This is the same shared-bus-vs-private-state principle as H36 (scope cross-call tempfiles by session id), applied to advisory-surfacing state rather than intermediate ceremony-op output. Full pattern shape, worked-example citation, and the load-bearing "advance the cursor only after emission, never at read time" ordering rule: `docs/wiki/hook-best-practices.md` § Exactly-once advisory surfacing.

### H41 — A stash cache accumulates unnoticed because nothing ever looks at `git stash list`

**Symptom.** A `git stash list` run for an unrelated reason returns entries weeks old holding thousands of lines of several sessions' in-flight work. Nobody knew the pile existed; no session reported losing anything, because the loss is invisible from every side — the stasher's tree looked clean, and the swept sessions' edits simply were not there next time anyone looked.

**Trap.** H6 (stale-pop) and H7 (wrong-owner) are both hazards of *acting on a stash you have already found*. Neither covers the case where nobody looks. `git stash list` is not on any routine path: no ceremony reads it, no status surface reports it, and a stash is invisible to `git status`, so a swept tree reads as clean. That makes accumulation the failure mode with no natural discovery event — the fleet found two such caches (19 entries, ~20,900 patch lines between them) purely by accident, one after three weeks. Time-to-detection matters more here than for H6/H7 because recoverability decays: the further HEAD advances past a stash's parent, the harder its content is to reconcile against what has since shipped.

**Rule.** Detection is now mechanical rather than remembered — that is the part worth recording. `/workday-start` Step 1.92 runs the engine repo's read-only `stale-stashes` counter each morning and surfaces any entry past the age threshold (default 7 days). It is advisory and never gates; it only guarantees the pile stops being invisible. The forward action on a surfaced entry is inspect-and-recover under H6/H7 discipline, never a drop — a stale entry may hold a sibling's only copy of real work. Do not treat the guards that closed the creation paths as making this redundant: they stop new caches, they do not surface existing ones, and a hand-run stash remains legitimate and untracked.

### H42 — Reverting a hunk to *disown* it (not to scope a commit) destroys a peer's uncommitted work

**Symptom.** A dispatched agent's diff contains files outside its brief. The EM runs `git checkout -- <those paths>` to undo the out-of-scope change and tells the agent off for it. The agent's denial turns out to be correct — a concurrent session was working that exact surface, and its uncommitted edits are now gone.

**Trap — three doors, one impulse, and only one of them has a pathspec answer.** The impulse is *"make this not-mine."* It reaches the working tree by at least three routes:

1. **Scoping a commit.** Answered by an explicit pathspec: scoping a commit never requires mutating the working tree.
2. **Disowning an edit you did not authorise.** *Not* answered by a pathspec — there is no commit involved. This is the door that has actually fired.
3. **Tidying a tree before a test run.** Same shape, same loss.

Two compounding factors make door 2 feel justified at the moment it fires:

- **A working-tree edit that appeared during your agent's run is not evidence your agent made it.** On a shared tree with active peers, "changed while my dispatch ran" is not attribution at all. Check for concurrent sessions on that surface before assigning authorship — and treat a specific, checkable denial from the agent as better evidence than any timestamp.
- **`git blame` on an *uncommitted* line carries zero authorship information.** It stamps `Not Committed Yet` with **the clock at the moment you run blame** — reading that back as "when the agent wrote it" is reading your own wristwatch and calling it a fingerprint. Never cite blame output on an uncommitted line as provenance.

Note the guard does not cover this door: `BLOCK-DESTRUCTIVE-GIT-REVERT` matches only whole-tree forms (`git checkout .`, `git restore .`, `git reset --hard`, unscoped `stash -u`). A *scoped* `git checkout -- <path>` is explicitly out of its match set, by design, so an operator can revert their own file. Door 2 is exactly a scoped checkout — prose is the only thing standing there.

**Rule.** **Never revert a hunk you did not write.** If a diff contains work outside the brief, the move is to **report it and stop** — never to revert it. On a shared tree you frequently cannot tell whose it is, and being wrong destroys work that lives in no commit, no stash, and no reflog. If it genuinely must come out of the way, `git stash push -- <path>` with a provenance message, never `git checkout --`. See H12 for the peer-detected case and H7 for stash-ownership discipline.

**A fourth door, easy to miss because the intent reads as blameless: reverting-to-probe, then restoring.** A test mandated to be observed failing against reverted code forces a `git show <sha>^:<path> > <path>` revert, a run, then a `git checkout -- <path>` "restore." That restore does not restore what was there — it restores HEAD. Any uncommitted work in that file, including a dispatched agent's just-handed-back edit that you told it not to commit, is gone silently, exit 0, and `git status` afterwards reads clean — which is exactly the wrong signal, since clean here means the change is gone. This is the EM's own dispatch protocol creating the hazard: telling an agent "do not commit — I will commit" is correct, but it guarantees a window, exactly the window an EM is probing and cleaning up in, where the only copy of valuable work is in the working tree. **Rule: commit before you probe.** Land every outstanding edit in the file first, so `git checkout --` afterward restores exactly what you intended because HEAD now *is* what you intended; if committing first is genuinely impossible, copy the file aside and restore from the copy, never from `checkout`. Before any `git checkout --` / `git restore` / `git stash` touching a path, `git status --porcelain -- <path>` and read it — a ` M` there means you are about to discard something, possibly a peer's. This is not an argument to let dispatched agents commit their own work; the fix is ordering (commit, then probe), never loosening who commits.

### H43 — Parking a load-bearing edit uncommitted in a *peer's* tree is not custody

**Symptom.** You land a fix in a sibling repo and deliberately leave it uncommitted — committing it isn't yours to do, and reverting it would re-expose a live vulnerability, because the peer's hook imports their working tree in-process and so the dirty edit *is* the live guard. Later it turns up at their `HEAD` as `auto-commit: N file(s) rescued at session stop (session <id>, <dir>)` — committed by a session that had no idea what it was committing.

**Trap.** The reasoning that keeps the edit uncommitted is sound about why not to *revert* and says nothing about who else can *commit*. A peer tree runs its own Stop-event auto-commit sweep (`scoped-safety-commits.md § 3b`): an unattended committer with **no confirmation gate of any kind**, grouping dirty files mechanically by directory under a generic safety-net message. A dirty file with no `touched.txt` record falls through `compute_scope()`'s **mtime fallback** and silently joins whichever session stops first. That § documents the mechanism as a same-repo concurrency hazard; nothing there says the sweep will equally adopt a change a *sibling* repo's EM parked on purpose.

For a security-guard change the cost is not the content — that survives intact — it is that an unreviewed guard edit reaches `HEAD` under a message carrying none of the incident context, destroying the audit trail that the change was ever reviewed. The edit was never one `git checkout --` from being lost; it was one Stop hook from being committed by a stranger.

**Rule.** Treat "uncommitted in a peer tree" as a state with an owner you do not control, never as a hold, and **never rely on dirtiness as a review gate**. If the edit must stay live, say so in the memo *and* tell the peer EM directly if live in the registry, so their sweep does not adopt it blind — or ask them to commit it deliberately with real provenance. If a rescue commit does capture it, say so in the thread rather than letting the generic message stand as the record. Same failure class as H4 and H24, one repo boundary out.

### H44 — Break-class fix-by-default meets a live peer's path claim, and the owner cannot be reached

**Symptom.** A break-class defect has a small, verified fix, and every file it touches is claimed by
a live peer session. Flag-severity doctrine says fix it by default; shared-tree doctrine says the
path is not yours. Attempts to reach the owner go nowhere — no registry name for the claiming UUID,
no reply, or they are mid-operation. Both rules are right and neither yields, so the disposition
gets improvised under pressure: take the path anyway, or drop the fix on the floor.

**Trap.** The two failure shapes are not symmetric, and neither is what it looks like from inside.
Taking the path reads as decisive; it is a silent write into work that lives in no commit, and the
peer discovers it as corruption of their own change. Dropping the fix reads as respectful; it
discards verification that has already been paid for, and the next owner of that file rediscovers
the defect from zero. A third improvisation — escalating to the PM as *"peer won't answer, what do
I do?"* — is the forbidden shape twice over: it is a break-class item sent up as a question, and it
makes the record contingent on someone else's next move.

**Rule — revert clean, land the described patch, report partial.**

1. **Do not take the path.** Ownership on a shared tree is unconditional; there is no break-class
   override. A tree a dozen sessions write to only works because the rule has no exceptions worth
   arguing at 200 lines of context.
2. **Attempt to reach the owner**, and stop attempting when it does not work. There is no time
   threshold and deliberately so — a threshold is a countdown to claiming someone's file, which is
   worse than the problem it solves.
3. **Revert your own hunks out of their files** and leave them as you found them. Yours only:
   H42 still binds every other line in the file.
4. **Land the change in a surface you own** — the property that matters, not a named file: a
   surface you can write at will (`state/bug-backlog/`, `state/debt-backlog/`,
   `state/improvement-queue/`, a spine row, a commit), carrying the **diff**, the **verification you
   actually ran**, and the **reason it is unapplied**. Not "surfaced to the PM", not an owner field
   no queue schema has, not a spinoff you proposed — anything contingent on another session's next
   move is a gamble, not a record. Same standard the memo-pickup doctrine applies to open items.
5. **Report it as partial, never as done.** A tested fix degraded into a described fix is a real
   loss, not a wash. Naming the residual is what stops the disposition becoming a way to look
   finished while shipping nothing.

The disposition preserves the work rather than the credit: the next owner of that file inherits a
verified patch and a reason, instead of a rediscovery. Reported by `example-game-repo-em` 2026-09-01 after
hitting it on a routine two-line MCP-registry fix. See H42 for the revert discipline, H43 for the
peer-tree custody case, and `docs/wiki/coordinator-tripwires/a-blocking-path-claim-with-no-reachable-owner-still-has-a-disposition.md`.

### H45 — A mass-deletion on a shared tree is more often a peer's legitimate operation than an accident

**Symptom.** `git status` shows a shared tree with hundreds or thousands of staged/unstaged deletions, looking like a catastrophic accident (a bad `rm -rf`, a botched migration, a wiped directory).

**Trap.** The reflexive response — `git restore` / `git checkout HEAD --` to undo what looks like damage — assumes the deletions are an accident. On a shared branch a large deletion set is frequently a peer's deliberate, PM-ratified operation in progress (a migration, a bulk archive move, a directory rehome). One incident: 1135 staged deletions from a PM-ratified migration a sibling session was mid-executing; a blind restore would have reverted real, sanctioned work.

**Rule.** Read `git log` (and `git fetch` if the peer might be on another machine) BEFORE running `git restore` on a mass-deletion. Confirm no peer session or in-flight plan explains it. Only restore once you've ruled out a legitimate concurrent operation — a restore against real work is one of the few hazards on this page with no undo once the peer's next commit lands on top.

### H46 — Bare `git commit` on a stale shared index absorbs phantom deletions — use a temp index for hunk-selective commits

**Symptom.** A bare `git commit` (no pathspec) on a concurrent-EM tree ships deletions for files you never touched, even though you never ran `git rm` or deleted them yourself.

**Trap.** The shared index can carry a sibling's in-progress deletion (staged via their own `git rm` / `git add -u`, not yet committed) at the moment you run a pathspec-less `git commit` — your commit absorbs their staged deletion as a phantom in your subject line, the mirror-image failure to H1/H3's staged-addition absorption. A stale read of the index is the trap; the index is shared and last-writer-wins regardless of who is reading it.

**Rule.** Never bare `git commit` on a concurrent-EM tree (H3's pathspec rule already forbids this; this is the deletion-specific consequence of ignoring it). For a genuinely hunk-selective commit on a shared file — where neither a file-level pathspec (H3's working-tree-bypass) nor `git add -p` cleanly isolates your hunks — build the commit from a private temp index instead of the shared one:

```bash
export GIT_INDEX_FILE=$(mktemp)
git read-tree HEAD                    # seed from HEAD, not the shared index
git apply --cached <your-hunks.patch> # or git add -p against this env
TREE=$(git write-tree)
git commit-tree "$TREE" -p HEAD -m "…"
git update-ref refs/heads/<branch> <new-sha>
unset GIT_INDEX_FILE
```

The temp index never touches `.git/index`, so a sibling's concurrent staging or committing cannot collide with it and your hunk selection cannot absorb their phantom deletion.

**That same fact is this route's own trap: `update-ref` on the checked-out branch leaves the shared index behind HEAD.** Every file the commit adds then reads as a staged deletion, and every file it changes as a staged reversal, so the next bare `git commit` by anyone undoes it. One incident: 129 staged deletions on a shared tree, built up by several such moves. Use this route only when a pathspec commit cannot isolate your hunks. Then, in the same step, run `git reset -q -- <every path the commit touched, added files included>` against the shared index with `GIT_INDEX_FILE` unset. Check `git diff --cached --diff-filter=D --name-only` before leaving.

**A zero-context (`-U0`) patch is unsafe for exactly this hunk-selective use, in a way that is invisible to the whole test suite.** Generating the isolating patch with `git diff -U0` and applying with `git apply --cached --unidiff-zero` is unsafe whenever a dropped (peer's) hunk sits *before* a kept one: a zero-context patch has no anchor text, so git applies each hunk at its literal recorded line number — numbers computed against a file containing both sets of hunks. Dropping the peer's earlier hunks drifts every later offset, and your additions can land past true EOF, producing a commit that is not valid code while the working tree stays correct. This is invisible to tests (they import the working tree, not the committed blob) and survives a naive grep (the symbol is textually present, just outside the function that declares it). After building such a patch, reconstruct the intended content directly (worktree minus the peer's hunks, offset-free when every hunk is a pure insertion) rather than trusting `-U0` line numbers, and verify the *committed* blob — `git show HEAD:<path>` through a parser — before moving on.

### H47 — Untracked new files in a shared tree get swept by sibling sessions

**Symptom.** A newly-written file you haven't yet committed disappears from disk with no `git log --diff-filter=D` entry for it — it never entered git, so there's no deletion to find.

**Trap.** Dirty is a claimable parking state on a shared tree, not a neutral one (H4/H24 cover the same mechanism for tracked edits). An untracked new file sits entirely outside git's protection until `git add`+committed; any sibling session's cleanup sweep, cruft-sweep, or blanket commit can claim, move, or delete it, and there is no reflog entry to recover from because the file was never in the object database.

**Rule.** Commit a new file promptly after writing it — the moment it's coherent, not batched for later. An untracked file you intend to keep should spend as little time `??` as possible; treat "still untracked after a few minutes" as exposure, not as a normal work-in-progress state.

### H48 — A background Workflow's own serial committer can leave a straggler; verify the tree post-Workflow

**Symptom.** A backgrounded Workflow reports its commit list as complete, but `git status` on the scope tree afterward shows an uncommitted file the Workflow's own committer should have picked up.

**Trap.** This is distinct from H24 (an external sweep deleting an executor's output between DONE and EM-commit) — here the Workflow's own serial committer is the thing that's supposed to commit everything, and it still leaves a straggler (a race between the last write and the committer's own scan, a file written just past its window). The returned commit list is not proof the tree is clean; it's a report from a component that can itself race the writers it's committing after.

**Rule.** After any backgrounded Workflow with a serial committer finishes, `git status` the scope trees explicitly rather than trusting the returned commit list as sufficient evidence. A straggler found this way is cheap to commit narrowly; one found later, after a sibling sweeps it, is not.

**The same shape hits hand-driven per-wave commits, not only a Workflow's own committer.** Per-wave explicit-path commits built from a wave's *self-reported* files can miss a file that a chunk wrote on a retry after dying, or that landed just after the wave's commit ran — leaving a component uncommitted while its consumer (an import, a wiring change) is already committed, an inconsistent tip the working tree hides. Before workstream-complete, `git status --short` over the WHOLE chunk/wave surface — not just the reported paths — and commit any straggler it turns up.

### H49 — A peer's sweep can strand ONE of your files in a multi-file change (the inverse of H1)

**Symptom.** A multi-file change you made lands with N-1 of its files committed and one silently absent, with no error at commit time — often the test file.

**Trap.** H1 is you absorbing a sibling's edits; this is the inverse — a sibling's sweep (blanket commit, `/workstream-complete`, cruft-sweep) can PARTIALLY absorb your own uncommitted multi-file change, taking some of your files and leaving others behind, because the sweep's scoping logic (mtime, touched.txt, directory) doesn't guarantee it treats a logically-atomic change as one unit. The stranded file is often the test, since it's frequently the last file touched and easiest for a heuristic to miss.

**Rule.** After any multi-file change lands on a shared branch, verify every file of it landed — individually, by name (`git show --stat` against your own file list), not by trusting that "the change committed" implies all its files did. This is the same discipline as H10 (path-filtered status lies) applied to your own outbound work rather than an inbound absorption.

### H50 — Don't leave a window between staging and committing on a shared tree

**Symptom.** Your `git commit` (with a correct pathspec) reports "nothing to commit" or lands fewer files than you staged, even though you definitely ran `git add` moments earlier.

**Trap.** A staged index entry is a shared resource the moment it exists — any concurrent session's pathspec-less `git commit` (H3) can claim it before you get back to your own `commit` call. Splitting `add` and `commit` across separate steps opens exactly this window; on a busy branch the window doesn't need to be long to lose the race.

**Rule.** Stage and commit in one gesture — `git add -- <paths> && git commit -m "…" -- <paths>` in a single Bash call (H3's agree-case form), never a staged index left open between calls. This is the symmetric case to H3's "inbound mirror image": there, a peer's pathspec-less commit sweeps YOUR staged files; here, the discipline that prevents it is closing the window entirely.

### H51 — Same-file concurrent fan-out: the file on disk holds BOTH agents' edits, not just the one that returned

**Symptom.** Two dispatched agents edit the same file on disjoint function scopes by design; the file's diff at commit time contains changes attributable to both, but only one agent has returned so far.

**Trap.** When two EM-dispatched agents are deliberately pointed at one file on disjoint scopes, the file on disk is a running union of whichever edits have landed — it does not wait for both to finish before reflecting either. Committing as soon as one agent returns, attributing the whole diff to that agent's brief, silently ships the other agent's in-progress edit under the wrong subject (or worse, mid-edit and incomplete).

**Rule.** Attribute before committing — diff the file against what the returning agent's brief actually covers, and don't assume a returned agent's declared scope equals the file's full diff. Commit only after ALL writers on that file have returned, or split the commit by hunk deliberately once you've confirmed which hunks belong to which agent. Distinct from the single-file-scope-not-serialized case (agents dispatched believing they had exclusive scope) — this is the case where the fan-out design itself puts two writers on one file on purpose.

### H52 — Verification has a shelf life on a shared branch; write the commit message from the diff, not memory

**Symptom.** A commit message asserts work that a peer had already undone by the time the commit landed — caught by a code reviewer, not the EM.

**Trap.** Verification performed at time T (ran the test, read the diff, confirmed the fix) does not remain true at time T+n on a shared branch — a peer's concurrent commit can undo or supersede what you verified in the interval, and nothing re-checks it before the commit message is written from that stale mental model rather than from what's actually about to ship.

**Rule.** Write the commit message from `git diff --cached`, not from what you remember verifying. If meaningful time passed between verification and commit, re-verify rather than trusting the earlier check — a shared branch means "I checked this a minute ago" is a claim with an expiry, not a fact.

### H53 — A commit range is not a review scope on a shared branch — it fails in both directions at once

**Symptom.** A `first-SHA..last-SHA` review or audit both swallows commits you didn't author AND misses your own work, which landed under a peer's intervening SHA.

**Trap.** On a busy shared branch, a commit range spanning your session's start and end SHAs is polluted by every peer commit that landed in between (over-counting), while your own work can simultaneously be under-counted if a peer's commit absorbed one of your files (H1's mirror image) — so the same range check can be wrong in both directions on the same review.

**Rule.** Don't use a raw commit range as a review or audit scope. Compute the touched-path histogram against your own file set instead (`git log --oneline -- <your-paths>` / `git diff <base>..HEAD -- <your-paths>`) — generalizes the range-vs-commit-list family beyond any one gate tool. Composes with H37 (workstream-complete auto-scoping over-scopes the same way).

### H54 — An executor's DONE is a claim about the moment it finished, not about now

**Symptom.** An executor's `DONE` report was true when written — the file existed, tests passed — but by the time the EM goes to commit, the file is unexpectedly clean or absent.

**Trap.** `DONE` is a point-in-time claim. On a shared branch, a concurrent session's sweep (a citation-stripping campaign, a cruft-sweep, a blanket commit) can wipe the file between the executor's report and the EM's commit, and nothing about the report itself signals that the interval is dangerous.

**Rule.** Run `git status` before committing on the strength of a DONE report, every time — not because the report might be dishonest, but because it might be stale. The catch here came only because the EM ran `git status` and found the file unexpectedly clean, not because it distrusted the executor.

### H55 — An entrypoint absent from settings `bin/` may be a peer's in-flight op, not a hallucination

**Symptom.** A diff or plan cites a CLI entrypoint that doesn't exist under `~/.agent-coordinator-settings/bin/` — reads as a fabricated reference.

**Trap.** Computed-skills fan-out can land a caller (a diff citing the entrypoint) before the entrypoint itself commits to disk on this repo's shared branch — a concurrent peer session's in-flight op, not an invented path. `mtime` cannot distinguish your own edits from a concurrent peer's, so a freshness check on the `bin/` directory doesn't resolve the ambiguity either.

**Rule.** Before concluding a cited entrypoint is fabricated, check for a concurrent peer session that could be mid-landing it, rather than treating "absent from disk right now" as proof of hallucination.

### H56 — Capture a commit's SHA in the same call as the commit; never re-derive HEAD later

**Symptom.** A `realized_by` / landing-record field gets stamped with the wrong SHA — a peer's commit, not the one it's supposed to record.

**Trap.** On a ~14-concurrent-session shared branch, a fresh `git rev-parse HEAD` run in a LATER tool call can silently return a peer's commit instead of the one you just made — the branch moved in the interval. There is no error; the wrong SHA reads as a perfectly valid commit.

**Rule.** Capture the SHA in the SAME call that makes the commit (`git commit … && git rev-parse HEAD` in one invocation, or read the SHA the commit command itself reports) — never re-derive `HEAD` in a subsequent call for a `realized_by`/landing-record field.

### H57 — The Edit tool's "modified on disk since you last read it" notice is a liveness signal

**Symptom.** An Edit call refuses with "file modified on disk since you last read it" while writing a paragraph you believe is yours alone.

**Trap.** Treating the notice as pure friction — re-read and overwrite — misses that it is flagging a LIVE peer having landed a fuller version of the exact content you're about to write. In one case, reading the diff first (16 lines the peer added vs. 2 the session had authored) showed the session's net contribution was zero; staging over it would have swept the peer's fuller version under the session's own subject line.

**Rule.** Read the diff before staging, not just before committing, whenever the Edit tool raises this notice. It is telling you a concurrent write happened on this exact file since your last read — treat it as evidence a peer is live on the surface, not as a stale-cache nuisance to clear.

### H58 — A whole-tree regenerator sweeps peer churn; an untrailered commit can permanently cost a chunk its attribution trailer

**Symptom (two related incidents).** (1) A schema-version-pins regenerator that rewrites every entry from the current working tree bakes in peers' uncommitted schema-version bumps — three times in one session on a shared branch. (2) An untrailered broad commit sweeps a finished chunk's three files before the EM can commit them scoped, permanently losing the chunk's `Deliverable-Id` trailer at close-out.

**Trap.** A "regenerate the whole file from disk" tool doesn't distinguish your intended state from a peer's in-flight, uncommitted churn sitting in the same working tree — it bakes in whatever is there at run-time, repeatedly, on a shared branch where the tree keeps changing between runs. Separately, any commit that lacks the trailer that ties a chunk to its deliverable record is a race target: whoever's broad commit reaches those files first wins the attribution, permanently, once the trailer-carrying commit never happens.

**Rule.** Never run a whole-tree regenerator against a shared branch without first checking the tree is clean of peer churn on the fields it rewrites (H60's measured-count discipline generalizes here too). For a chunk nearing close-out, commit it scoped with its trailer BEFORE any broad/blanket commit window opens — an untrailered chunk sitting dirty is exposed to exactly the sweep this hazard describes, with no recovery once it happens (see H59).

### H59 — An unscoped peer commit can strip a concurrent session's chunk attribution, with no available remedy

**Symptom.** A chunk's work is present and correct on disk and in history, but its `Deliverable-Id` trailer is gone — a different session's unscoped commit swept the chunk's files before its own scoped commit landed, taking the content but not under the trailer that would tie it to the deliverable record.

**Trap.** The work survives in history but reads as never-shipped to close-out's join, since the join keys on the trailer, not on content presence. There is no remedy: forging a trailer onto a successor commit is forbidden (it would misattribute authorship of a commit to something it didn't do), so once the sweep happens the attribution is permanently lost, not merely delayed.

**Rule.** The only honest move once this has happened is to say plainly which occurred: leave the plan/chunk unstamped, or stamp it on directly-verified delivery while stating that the attribution trailer was lost to a peer sweep — never paper over the gap by inventing a trailer after the fact. Prevention is H58's rule: commit scoped with the trailer before any broad-commit window opens, since there is no cure once it's swept.

### H60 — On a shared tree, a measured count measures your peers too

**Symptom.** A ceremony's `known_red_count` (or any other measured-and-ratcheted count) is re-measured and written into a shrink-only field; a short time later the same command returns a much larger number because a peer's large uncommitted change sat in the shared tree during the second measurement.

**Trap.** A measured count on a shared tree is never purely a measurement of your own work — it also measures whatever every peer currently has dirty in the tree. The honest-looking response to a jump ("raise the ratchet to match reality") permanently bakes a peer's in-flight, uncommitted, possibly-broken change into a shrink-only invariant. `git worktree` is banned fleet-wide (see § The model — a shared bus, not a workspace), so there is no isolated clean read available at all — you cannot dodge this by measuring elsewhere.

**Rule.** Before writing any measured count into a durable ratchet field, run `git status --short` and check whether the tree is dirty. If it is, don't write the raw number: name the delta and its likely cause (a peer's uncommitted change) in the record instead of silently ratcheting to match a contaminated read. Composes with H58 (a whole-tree regenerator bakes in the same kind of peer churn, for a different field shape).

### H61 — A correction of a peer's claim inherits none of that claim's verification

**Symptom.** A peer's diagnosis of a shared-tree defect is checked, found wrong, and corrected — the correction is published as doctrine, and it is also wrong. Confidence in the correction is *higher* than an ordinary claim would earn, because disproving the peer's version feels like it verified your own.

**Trap.** Disproving someone else's claim is not evidence for yours; the two mechanisms are independent and the energy spent on the first buys nothing toward the second. Two ways this compounds on a shared, concurrently-mutated tree: a peer-supplied tell arrives with a confident mechanism attached and gets inherited without being independently tested (one `grep` of a second instance would have killed it here); and a point-in-time read (`ls`, a file's presence, a directory's contents) is one frame of a tree that dozens of live sessions rewrite continuously — publishing off a single read, in either direction, risks describing a transient state as a permanent defect. The actual defect here was neither diagnosis: a resolver was **transiently** displaced during a live migration, and the window closed on its own before either session's "fix" landed.

**Rule.** Re-verify your own correction at the same standard you just applied to the claim it replaces — never skip that step because the other side was demonstrably wrong. Treat a peer's observation as data, not verification, even one that arrives with a mechanism attached. When reporting on anything concurrently mutated, state the observation window the read was taken in. What actually catches wrong diagnoses on a shared tree is cross-session verification — a different session checking the claim against its own tree — never the author re-reading their own conclusion.

### H62 — A rule that holds at one seam evaporates at the adjacent one, while still reading as coverage

**Symptom.** A protective rule is correctly written, tested where it was written, and true within its own frame — and still fails, because a neighbouring operation reaches the same object store, file, or state and was never covered. Nine independently-found instances on this tree share the shape: `cwd` establishes identity for reads but degrades to ambient at commit; scoped-staging discipline (`git add -- <path>`, never `add -A`) holds for a bare `git commit` and is irrelevant to `git commit -- <pathspec>` vs. `--amend` (which rebuilds from the index regardless of what was staged); "verify the pathspec against the tree" holds before a commit and inverts after one, where absence reads as success rather than divergence; publish-then-dial verifies a NEW op's first dial and is invalid for every subsequent fix against a warm server holding the old module; a mass-deletion pre-commit gate fires on `git commit` and never on `commit-tree`, so a guard's zero-prevention record is indistinguishable from "was never asked"; and `git write-tree` reports failure for a present index but not a missing one — against a nonexistent `GIT_INDEX_FILE` it returns the empty-tree sha (the output of `git hash-object -t tree /dev/null`) with exit 0 and empty stderr, so every upstream `.ok` check is blind and the "tree" it hands to `commit-tree` is empty.

**Trap.** A rule with a hole in the middle gets found because something breaks; a rule that stops at a seam does not break anything visible — it stops applying, and nothing reports that a rule stopped applying. The remaining, real protections supply false confidence for the whole rule. Worse, a rule's own mitigation can evaporate at the very next seam it should have covered: "use a scoped `git add`" is correct advice one command before a bare `git commit` reads the whole index anyway, so following the mitigation carefully is exactly what stops a session from checking further. And a check phrased as "verify the pathspec" carries no temporal anchor, so it gets carried across the act it was meant to gate and silently inverts.

**Rule.** For any enforced rule, before trusting it: enumerate the neighbouring operations that reach the same object store, file, or state, and ask whether the rule (and any mitigation layered on it) still holds at each one — `commit` has `amend`; `add` has `commit`; `before` has `after`; `new` has `changed`. Separately, before concluding a guard is ineffective from its outcome record alone, check whether it was ever reachable for the failure mode in question — a guard with a perfect record can mean "prevented everything" or "was never asked," and only the invocation path discriminates; acting on the outcome record risks deleting a correct guard while the real bypass stays live. Before any `git write-tree` under `GIT_INDEX_FILE`, test that the index file exists (`test -f "$GIT_INDEX_FILE"`), and after it refuse the empty-tree sha (the output of `git hash-object -t tree /dev/null`) unless an empty tree is the intended result — exit status and stderr cannot distinguish an empty write from a real one. Grep the tripwire registry for the mechanism before re-deriving it: a rule that already holds, correctly registered, is still worth nothing if nobody searches before constructing.

### H63 — A peer request is not a dispatch, and a stalled one looks exactly like work in progress

**Symptom.** An EM hands work to a peer session, then reports upward that it is "waiting on" that peer. The work has not moved; the peer exited long ago. In the observed case three roadmap batons sat untouched for 24 minutes behind a peer that had already gone, and the PM's reply was two words: "waiting on... whom?"

**Trap.** Asking a peer is a request, not a dispatch. It carries no accountability, no completion signal, and no liveness guarantee: the peer can decline it, sit on it, or exit without telling you, and all three look identical to work in progress. A dispatched agent reports back and its absence is detectable; a peer request fails silently.

**Rule.** Work you own goes to your own dispatched agents, always. Never route critical-path work to a peer session. Before reporting anything as blocked on another session, confirm that session is alive (one free call). If a peer holds something of yours and has gone quiet, take it back: confirm liveness, say plainly that you are reclaiming it, and re-dispatch to your own agent.
