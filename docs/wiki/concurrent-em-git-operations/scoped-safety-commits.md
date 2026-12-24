# Scoped Safety Commits

<!-- distilled from internal specs and dogfood session notes -->

**Invocation form.** Every `coordinator-safe-commit` example below is written in its POSIX-host
form. On a PowerShell host, resolve it per rung 0 / Shape W in
`coordinator/snippets/resolve-coordinator-bin.md` instead of transcribing the POSIX expansion
literally.

**System:** coordinator
**Sibling:** this page's enforcement machinery defends against a symptom-indexed hazard catalog maintained alongside it — that catalog covers the *why*; this page covers the *how*.

---

## The Default: Scoped Commit Form

**The trailing pathspec is not the scope guarantee — it is a cheap proxy for one, and the proxy is only valid while the index and the worktree agree on those paths (per SC-DR-015).** When they agree — the common case, you edited, you staged, nothing else changed those paths — `git add -- <paths> && git commit -m "<subject>" -- <paths>` is the default for scoped commits (per SC-DR-008). When you deliberately staged something the worktree does not match (partial-hunk staging, `git apply --cached`, a private `GIT_INDEX_FILE`), the trailing pathspec destroys your staging silently — **and a bare pathspec-less commit against the shared index is not the fix either** (that horn absorbs whatever a peer staged in the meantime; see SC-DR-015 below). Use `ceremony.commit_v2` (`coordinator_core/git/commit.py` :: `commit_paths`) — it builds the commit's tree from the paths you name rather than reading the shared index, so there is no horn to classify — or the private-index recipe at § SC-DR-015 if the op isn't reachable. For a deliberately-staged path (partial-hunk staging, `git apply --cached`), name it in `commit_v2`'s `prefer_staged` parameter so the commit reads the staged blob rather than worktree bytes — see § The hunk limit below for the case this exists to close. A plain `git commit` is NOT a fallback for the op, and for a dispatched agent it is hard-denied by caller identity. See § SC-DR-015 for the full ruling. `coordinator-safe-commit` is reserved for the authorized sites below.

**Structural floor (per SC-DR-014):** `block-blanket-git-add.sh` (folded into the coordinator engine's `coordinator_core.bash_guards` via `preuse-bash-dispatch.py`; the old shell-script version removed) (BLOCK-BLANKET-GIT-ADD tripwire) hard-denies `git add -A` / `git add .` / `git add -u` and bundled blanket-flag forms when cwd is the Claude Code meta-repo. The hook bypasses the Phase-5 warn-first soak gate (SC-DR-003) under the unambiguous-command-class carve-out — literal pattern-match, no per-session state, zero legitimate in-repo uses outside the override paths. Helper's `--blanket`/`--override` paths use `_COORDINATOR_SAFE_COMMIT_INTERNAL_BLANKET=1` to bypass; emergency callers use `COORDINATOR_OVERRIDE_BLANKET_ADD=1` (env-only, NOT inline prefix). Also: `coordinator-safe-commit` defaults to `--expected-owner em-only` when no ownership flag and no `--expected-branch` is passed — a defence-in-depth gate against executor self-commit on executors that forget the no-commit rule. See SC-DR-014 below.

| Invocation | Sites | Flag |
|---|---|---|
| `--blanket` | `/workstream-start`, `/update-docs` (Phase 0 `:51`, Phase 8b `:53`+`:71`, Phase 9 `:212`), `pipelines/relay-protocol.md:160` | `--blanket --invoking-command <name>`, `<name>` in {workstream-start, update-docs, relay-protocol} |
| `--expected-branch` | **SUPERSEDED by M4 (see the PM's commit-model ruling)** — subagents do not commit at all, so the carve-out this row describes has no caller; `agents/executor.md`'s self-commit path is removed | ~~`--expected-branch <name>` per **SC-DR-006** — only the bash helper fails-closed on wrong-branch; LLM executors are non-deterministic~~ |

Raw `coordinator-safe-commit "<subject>"` (no flags) is **deprecated**.

### Why plain scoped `git` is the default, not the helper

The scoped-commit helper's session-detection cannot converge on correctness under real concurrency — parallel-executor commits absorb each other, `--scope-from` fallback widens race windows, and silent no-ops ship with no FAIL signal. Plain `git add -- <paths> && git commit -m "<subject>" -- <paths>` is cheap, reliable, and carries none of that session-detection surface. The structural fix (touch-tracker, mtime fallback, scope helper — § The Structural Fix — Components below) remains in use for the authorized sweep sites, where its semantics actually fit; everywhere else, plain scoped git is the rule (per SC-DR-008). See § Carve-Outs and Why for the current authorized-site list.

---

## Commits Are Quick-Saves, Not a Verification Gate

**Diff size is not a gate — the branch IS the review buffer.** A commit on a workstream branch is
a checkpoint, not a claim that the change has been reviewed or that the full test tier has run;
review and cadence gates happen at the ceremonies that read the branch, not at every commit.

**Never `--no-verify` / `--no-gpg-sign`** unless PM-authorized (`COORDINATOR_OVERRIDE_NO_VERIFY=1`)
— skipping hooks or signature verification on a shared branch removes a safety net every
concurrent session on that branch is relying on, not just your own.

---

## Why This Exists

Blanket staging (`git add -A`) is fine for a solo session and an audit-trail lie the moment two sessions run concurrently. The failure mode is asymmetric and invisible: Session A's safety commit subject says "stub(W2): apply PM decisions" but `git add -A` also hoovers up Session B's unstaged edits. `git log` becomes useless as an audit surface — subject describes one workstream, diff contains another. **Doctrine alone cannot fix an asymmetric risk** — a disciplined Session A is still polluted when concurrent Session B runs `git add -A`. The fix is structural on two surfaces: each session tracks what it touched and commits only that (§ The Structural Fix — Components below), and no surface prescribes blanket staging outside the named carve-outs.

<!-- src: plan01-011 -->
**Every ceremony except the named carve-outs is scoped-staging-only.** § Carve-Outs and Why is the authoritative current list of blanket-staging exemptions; nothing else — pickup, handoff, mid-work safety commits, phase commits, staff-session, deep-research phases, distillation, merge-to-main pre-flight — is exempt.

---

## The Structural Fix — Components

### 1. Touch-Tracker Hook (PostToolUse)

A PostToolUse hook fires on `Write|Edit|MultiEdit|NotebookEdit` only. Every time one of these tools runs, the hook extracts `tool_input.file_path`, normalizes it to repo-relative, and appends it (deduped) to:

```
.git/coordinator-sessions/<session-id>/touched.txt
```

The session directory is created on first touch (or at `/workstream-start`). It also contains:

```
.git/coordinator-sessions/
├── <session-id>/
│   ├── started_at          # ISO timestamp
│   ├── head_at_start       # SHA at session start
│   ├── touched.txt         # a session's CURRENTLY-CLAIMED paths, not a
│   │                       #   durable history of everything it touched
│   │                       #   (ratified by a sibling-repo decision). A
│   │                       #   session writes only its OWN record.
│   │                       #   Append-only on disk; see below for the
│   │                       #   release event-log format.
│   └── meta.json           # session goal, branch, last-activity, PID
```

**Bash tool calls are tracked only where the caller's own command text names the path it writes.** A write sink the command literally names — a `>`/`>>` redirect, `tee`, `sed -i`, a `cp`/`mv`/`git mv` destination, an `open(..., "w")` inside a heredoc payload — records a claim like any Edit/Write. A write the command does not name — a script computing its target at runtime, a path arriving through `xargs`, a nested script's own writes — records nothing, and that residue is **enumerated pre-commit in the `unclaimed` bucket** (§ Component 2), never silently absorbed. Coverage is deliberately partial and under-claiming: extraction never guesses a path the command does not state, so it cannot reach a peer's file. **A shape the extractor misses is an ordinary coverage bug against that named list, not a reopening of this rule.**

**Negative-spec — the admitted mechanism is EXTRACTION from the caller's own command; the banned one is ATTRIBUTION by timing.** The line is which question the mechanism has to answer. Reading a path out of the command text answers none — the command is the calling session's own by construction, so a target it names is that session's write, with no race and no peer to mis-claim. A post-hoc mtime scan or a `git status` delta bracketing a Bash call answers "who wrote this in that window," and on a tree with a dozen concurrent sessions it cannot distinguish "my Bash wrote this" from "a live peer wrote it during my Bash call." **That ban is unconditional and is not softened by anything above** — no timing-derived detector is admissible, however cheap or however narrow its window. Where extraction is silent, *attribution is still resolved at read time, by subtraction, biased safe* (Component 2's `unclaimed` enumeration; Component 3's Foreign-set subtract; `:146`'s named residual). A proposal to widen Bash-write coverage belongs at the extractor's shape list or at the read-time projection — never at a clock.

**Release events (ratified by a sibling-repo decision).** `touched.txt` is a record of *currently-claimed* work, not a durable history, so a session may release a path it has committed clean. Release is an **append**, never a deletion: deletion needs read-modify-write on a file whose lock-free append discipline exists to forbid exactly that. `T <path>` claims, `R <path>` releases, last event wins per path, a bare line is a legacy `T`. Every reader therefore needs a last-event-wins projection, not a bare line set. **Confirmed against the engine writer** (`coordinator_core/ops/session/scope.py` — `compute_scope` folds through `parse_touch_event`; `project_self_scope` and `project_peer_claims` both project last-event-wins rather than pruning): a reader that greps for a path and stops at the first hit reads a released path as still held.

**Touch-list entries written before 2026-08-03 carry a shape the current writer does not produce.** They are relativized against `<repo>/.git` rather than the worktree root, producing `../`-shaped paths. The writer derives the main worktree root from the common dir and normalizes, and the fan-out receiver fail-closed rejects absolute and `../` entries, but existing files are not retroactively repaired. A reader over historical touch-lists must expect the old shape and reject rather than resolve it. The date is the discriminant a reader needs to tell which files are affected — it is data, not a dateline.

Release interacts with the Bash-write exclusion above: a path released after a clean commit and then re-dirtied through Bash has no claim re-recorded, and a co-toucher finds no owner. Resolve that at the read-time projection, and resolve it *asymmetrically* — the one log, two readers, opposite safe defaults:

- **Peer-facing** ("does anyone own this path?") — a released path that is dirty with mtime later than its `R` event projects back to CLAIMED. Over-claiming makes a co-toucher back off.
- **Self-facing** (the releasing session's own staging scope) — stays RELEASED absent a real `T`, so a peer's concurrent write can never widen `my_scope`.

The two readers want opposite answers under ambiguity, which is why "was that write mine or a peer's?" never has to be answered.

### 2. Unclaimed-Dirt Enumeration at Commit Time (the mtime fallback is RETIRED)

**The helper does not union mtime-dirty paths into scope, and no read-time mechanism adopts a Bash write on its own.** Always-on adoption of unclaimed dirt was retired on the engine plane; scope is computed from the claim index alone, and a dirty path no session claims is *named*, never staged. Do not rebuild an mtime-style adoption fallback: adopting on recency is the attribution question SC-DR-001's negative-spec both refuse.

What this component still owes, and it is load-bearing: **enumeration**. SC-DR-022 half 1 — the operator's `--include-orphans` remedy for the SC-DR-021 (d2) residual — is safe *only* because the refusal names the candidate paths. A report that folds a session's own shell-written file into an aggregate count leaves the operator with nothing to adopt. An `unclaimed` bucket (dirty, claimed by nobody, listed by path) is therefore doctrine; automatic adoption of that bucket is not.

### 3. Scoped Commit Helper (`coordinator-safe-commit`)

Replaces `git add -A && git commit -m "..."` patterns. Migrated to the coordinator engine's `coordinator/bin/` — located at:

```
coordinator engine coordinator/bin/coordinator-safe-commit
```

**Scope computation:**

```
MY_SCOPE = touched.txt − ⋃(other_active_sessions.touched.txt)
```

The helper:

- Runs `git add -- <MY_SCOPE>` (explicit pathspec, only this session's files)
- Commits with the provided subject
- **Orphan policy:** A file is dirty and no session claims it → warn, naming every such path: "orphan dirty paths: X, Y — not staged; commit explicitly if yours." Does NOT auto-stage orphans, and never adopts on recency.
- If paths are claimed by another active session's `touched.txt`, logs "skipping X — owned by session B" and continues.

**A large unattributable-file count is expected noise, NEVER a reason to hold your commit.** On a hot shared `work/*` branch, dozens of dirty paths owned by concurrent peers is the normal steady state — 97 files across 11 live sessions, 28+27 growing mid-ceremony, 51 more on another occasion — all observed-normal, not anomalies. The orphan policy above exists precisely so that count cannot reach your commit: orphans are warned, never auto-staged, and sibling-claimed paths are skipped. A scoped `git add -- <your paths> && git commit -- <your paths>` is unaffected by how dirty the rest of the tree is, so **commit your own pathspec regardless** — do not wait for a "quiet window" and do not attempt to disposition peer-owned files. Deferring a finished, scoped commit because the tree looks busy is the commit-hesitancy anti-pattern, and it has real cost: the deferred work is what a crash loses, and a real `--amend`-with-no-pathspec incident (which destroyed a peer session's commit message) began as exactly this hesitation.

**`--blanket` enforcement:** The `--blanket` flag is accepted only when `--invoking-command <name>` (the warm launcher does not forward a `CLAUDE_INVOKING_COMMAND` env prefix) names one of: `workstream-start`, `update-docs`, `relay-protocol`. Any other caller gets:

> "`--blanket` is only valid from the authorized sweep ceremonies. Use plain `git add -- <paths> && git commit -m \"...\" -- <paths>` for scoped commits, or `COORDINATOR_OVERRIDE_SCOPE=1` for emergencies."

This prevents `--blanket` from becoming `git add -A` by another name. `update-docs`, `relay-protocol` each run a single Sonnet executor serially per pipeline (no parallel fan-out, so the concurrent-callers absorption mechanism cannot recur; per SC-DR-008). `/workday-complete` is not on the allow-list — it uses `workday-complete-step2_5-dirty-tree.py`, a path-classifier that does not use `--blanket`.

### 3b. Safe-Commit Auto-Commit (`session.safe_commit_offer`) — stop-event mechanical aid

Motivated by TWO distinct failure shapes: (1) a session ran `git add -- <path>` then a **bare** `git commit`, twice — the bare commit inherited the whole shared index and swept a peer session's staged work into a commit describing something else; (2) the larger concern — some sessions finish their work while forgetting to commit at all, which is real data loss on a machine failure, not just misattribution. A hard deny was rejected as the fix (too blunt a salve), and an initial offer-with-one-confirmation design was rejected too — being asked whether to commit was itself the defect. Run it and report the outcome after the fact, with no confirmation gate.

`session.safe_commit_offer` is a registered engine op (scope `"none"` — identity is not taken from the environment), dialed via `coordinator-invoke session.safe_commit_offer '{"cwd": "<repo>", "session_id": "<caller's id>", "message": "<subject>"}'`, never a bareword. The payload is one positional JSON string; a `k=v` argument list does not parse, and `--repo` is refused outright on a scope-`"none"` op (`-32603`). **Every caller passes both `cwd` and `session_id`.** `cwd` selects which tree is scanned; it does NOT establish identity. The op refuses outright — `caller identity could not be established` — when neither an explicit `params.session_id` nor an identity carried on the wire is present, rather than degrading to the environment of whoever spawned the warm server. Degrading to ambient identity is a defensible fail-safe for a READ; on a commit it is not a degrade but a misattribution of someone else's work, which on a MUTATING no-confirmation op is the worst available failure mode. It computes this session's safe pathspec — the same `MY_SCOPE` computation Component 3 uses (`compute_scope()`, with a dispatched sub-agent's touched-files union added in as an additional candidate set, `"exact"` mode only, never `"broadened"` — see the engine module's own docstring for why: `"broadened"` returns an identical candidate union for every concurrent session, empirically confirmed, which would hand a live peer's files to whichever session's stop-event fires first under an UNATTENDED committer) — and then **commits and pushes it, with no confirmation step of any kind.** It commits via `coordinator_core.git.commit.commit_paths` (the same call `ceremony.commit_v2` makes) and **owns no push at all** — publication is left to whichever cadence checkpoint runs `push_outstanding()` next. It returns what it committed (paths, sha, push state) and what it excluded and why (`owned by session <id>` / `untouched by this session`) in its `rendered` field — echoed AFTER the fact, never as a gate before it. An empty result is a valid "nothing to commit" outcome, not a failure. `/handoff`'s § Safe-Commit Auto-Commit step is the consumer.

**Observed failure: the op can resolve the WRONG session identity even with `cwd`/`session_id` both passed explicitly.**  A live incident showed the op return a peer's session identity and commit five of that peer's files under the caller's message, while leaving the caller's own dirty paths uncommitted. Passing `cwd` explicitly via `--params-file` is the mitigation `/handoff`'s dirty-tree residue names for exactly this failure, on the reasoning that a scope-`"none"` op cannot take identity from the environment; passing it did not prevent the misresolution here. This matters more than an ordinary bug because the op's whole purpose is to stop one session's commit from sweeping a peer's unrelated work — a misresolved identity does not fail safe, it inverts the blast radius, committing exactly the tree the op exists to protect. **Practice:** read the returned `session_id` and confirm it is yours before trusting what was committed; treat `groups[].paths` naming files you don't recognize as the second check, and stop there. If it has already misfired, do not revert the peer's now-committed work on a shared tree — the content is intact, only the attribution is wrong; file the misattribution and commit your own files by hand with an explicit pathspec instead. 
**Grouping and messaging.** Bare invocation (`message` omitted) groups mechanically by directory with a bounded subject and the full path list in the commit BODY (not the subject — an enumerated file list in the subject is unreadable past a handful of files and is worse archaeology than no automation). A caller with real judgment (an EM mid-`/handoff`) should prefer the `message` param or the `groups` param (an inline list of `{"paths": [...], "message": "..."}` objects, mutually exclusive with `message`) to author real per-group descriptions instead of relying on the mechanical default — any path named that isn't actually in the computed safe pathspec is silently dropped, never committed, so this is strictly additive judgment, not a way to widen scope.

**Framed explicitly as a safety net, not the primary path** — the PM's own words: "if I have to commit, it's a safety [net] because someone forgot to commit." The commit body says so plainly rather than pretending to be a curated, deliberate change; the deliberate commits an EM makes during its own session remain the good archaeology.

**Multi-session overlap on the SAME file is accepted collateral, by explicit PM ruling — not a defect this mechanism solves.** "that's a hazard of a many-EM workflow." This mechanism only prevents the bare-commit-sweep shape and the forgotten-commit shape above; it does not arbitrate two sessions that both legitimately touched one file.

**A separate, narrower hazard exists here, and its population and resolution direction are measured, not assumed (a sibling-repo measurement):** a dirty file with NO `touched.txt` record anywhere is invisible to the exact/broadened choice above (that only governs sub-agent fan-out) — it instead flowed through `compute_scope()`'s then-existing mtime fallback (since retired — § Component 2). Twelve SIGKILL runs measured that the population reaching this path is **not** a crashed peer, contrary to the earlier framing here: a crashed session's `touched.txt` survives process death intact (`locked_write.locked_rmw`'s atomic mkstemp+replace under an `flock` the kernel releases on death — no held handle, no session-end flush needed), and a live peer computing scope over a dead session's files finds them still claimed by that survivor and skips them, never adopts them. What actually flows through the fallback is a healthy, running peer's Bash-mediated or engine write: `track_touched_files` records only `Write`/`Edit`/`MultiEdit`/`NotebookEdit`, so anything landed via Bash, `git apply`, or a script has no session's `touched.txt` entry — the normal path for a large class of writes, not an exceptional one. **The "or the engine itself" clause that previously stood here is stale and is struck:** an engine op routed through the dispatch chokepoint now self-reports the paths it actually wrote, so it *does* record a claim. See § SC-DR-021 for what that producer covers and, more importantly, what it deliberately does not. The resolution direction moved with the measurement, and then moved again: an unclaimed candidate never joins the caller's `safe_paths`, and `compute_offer`'s `orphans` key is now empty by contract — the dirty view is a separate read. **The unclaimed set is therefore not enumerated anywhere at the offer today** — that enumeration is what § Component 2 still owes, and SC-DR-022 half 1 depends on it — an orphan is visible and recoverable, a misattributed commit is silent and corrupts `Session-Id`-trailer-derived coverage/chain-ancestry accounting. Declined paths are logged to the session-end diagnostics sink, bounded, advisory-only, never blocking a commit — this is the same orphan-warned-never-auto-staged pattern the rest of this doctrine already uses, not a new mechanism.

**Trigger reliability matters as much as the computation.** `/handoff` is a voluntary skill invocation — an EM that never runs it never gets the rescue. The reliable, unattended trigger is a `SessionEnd` hook (fires exactly once, when a session is genuinely over, regardless of whether `/handoff` ran — see the existing `sessionend-archive-session.py` hook for the same-shaped precedent). As of this writing that wiring is NOT yet registered in `coordinator/hooks/hooks.json` — `/handoff` is the only wired consumer. `/workday-complete`, `/workstream-complete`, and `/merging-to-main` are deliberate end-of-work ceremonies an EM chooses to run, not unattended triggers either, so a session that stops without invoking ANY of these currently has no rescue.

### 3c. A deliberately-uncommitted edit parked in a SIBLING repo's tree is not custody — that tree's own auto-commit sweep is a live actor

§ 3b's `session.safe_commit_offer` is this repo's own unattended commit sweep, but the same class of mechanism exists on every repo that has adopted it, and a session working across a repo boundary is exposed to the sibling's sweep, not just its own. Deliberately leaving a live edit uncommitted in a **peer repo's** tree — reasoning that an in-process import already made it "live," so committing can wait — does not account for that tree's own Stop-hook auto-commit sweep. The sweep fires on session end regardless of which repo dispatched the work, picks up the uncommitted edit as ordinary dirty state, and commits it to that repo's HEAD under a generic rescue message with no incident context: an unreviewed change reaches HEAD carried by a session that had no idea what it was committing.

**Rule.** An edit is not "safe uncommitted" merely because something in-process already reads it live. If the edit lives in a repo other than the one your session is scoped to, that repo's own end-of-session mechanics — auto-commit sweeps, safety nets, whatever it runs — are a live actor on it the moment you stop touching it, and they run with none of your incident context. Commit or explicitly hand off anything you leave in a sibling's tree; do not park it on the theory that its liveness elsewhere is a form of custody.

### 4. Bash-PreToolUse Scope Guard (the coordinator engine's `check_validate_commit` Check 5, formerly `validate-commit.sh`)

Before any `git commit` Bash call, the guard reads `MY_SCOPE` and the staged file set. If staged ⊄ MY_SCOPE, it emits a warning naming the foreign files and the likely owning session.

**This is distinct from git's `.git/hooks/pre-commit`.** The Bash-PreToolUse scope guard fires when Claude Code is about to run a Bash call that starts with `git commit` — it intercepts at the tool-use level, before the shell command runs. Git's pre-commit hook fires inside the git process, after the shell command starts. Different surfaces, different blocking semantics. Both can be active simultaneously; the Bash-PreToolUse guard is the coordinator's layer.

Default posture: warn-only. **Strict (blocking) mode IS live**, not dormant — `COORDINATOR_SCOPE_STRICT=1` promotes Check 5 from advisory to a hard DENY (`coordinator_core/bash_guards/dispatch_checks.py::check_validate_commit`; tested in `coordinator_core/bash_guards/tests/test_check_validate_commit.py::TestCheckFiveStrictModePromotion`). This supersedes the prior "never ported to the engine, dormant" claim in this section, which described the bash-era gap before the native port landed — do not cite the old claim as current. The env var is unset repo-wide by default (warn-only remains the default), so flipping it is still an explicit opt-in, not something that silently activated.

**Do NOT flip `COORDINATOR_SCOPE_STRICT=1` globally without first confirming the false-positive source below is fixed on your install.** On an unpatched install, Check 5's advisory computes `MY_SCOPE` via `compute_scope()` alone, which has no notion of `.git/coordinator-sessions/.agents/<agent_id>/touched.txt` (the per-dispatched-subagent touch record — Component 7 above) — only the EM session's own `touched.txt` plus mtime. A file edited *only* by a dispatched executor/subagent (never by an EM-context tool call) is therefore invisible to the advisory's scope set and gets warned "likely owned by orphan" even though it is legitimately the EM's own fan-out output — `coordinator-safe-commit`'s actual commit-time scope computation unions in `my_agent_touched(session_id, "broadened")` (bin/coordinator-safe-commit ~:1304-1318) and would have staged the same file cleanly. **On a patched install:** `check_validate_commit`'s Check 5 performs the same union before comparing against staged files, so the advisory previews what the real commit-time helper would actually do. On an unpatched install, a large fraction of "orphan" warnings observed in a session with any subagent dispatch are false positives of exactly this shape — under strict mode, those would hard-block every dispatch-produced commit. Verify your install has the fix (grep for `my_agent_touched` inside `check_validate_commit` in `dispatch_checks.py`) before relying on strict mode's false-positive rate being low.

**The binding constraint on a global flip is § 149's unattributed-warning hazard class, not the
`.agents` fix — and that hazard class is measured.** A fleet-wide read of every
`.git/coordinator-sessions/*/scope-warnings.log` across nine coordinator-enabled repos
found **6197 foreign-staged warning lines across 188 sessions, of which 6078 — 98.1% —
carry no owning session at all** ("unknown owner", formerly "orphan"); only 119 (1.9%) attribute to
a named session. The distribution tracks engine-write volume, not repo size: the two doctrine
repos account for ~70% of the total. A spot-check of four such files against all 233 `touched.txt`
files in the repo that produced them confirmed them genuinely unrecorded engine-op output — the
unattributed label was *correct*, exactly as § 149 predicts, not a false positive.

**Read this as: fixing `.agents` does not open a near-term path to a global flip.** At a 98%
unattributed rate, `COORDINATOR_SCOPE_STRICT=1` set repo-wide would hard-block essentially every
commit that touches engine-written or Bash-mediated state — which is most of them. That is
consistent with the PM's 2026-08-03 warn-only ruling, and it is a property of what
`track_touched_files` records (`Write`/`Edit`/`MultiEdit`/`NotebookEdit` only), not a bug awaiting
a fix. Strict mode remains correct as a **narrow, per-invocation opt-in** on a surface whose writes
are known to be tool-mediated; the global flip is not a queued next step.

### 5. Workstream-Anchored Scope (Handoff/Pickup)

`/handoff` and `/pickup` are workstream-specific. At pickup time the resuming session hasn't touched anything yet, so the touch list is empty. Solution: handoff docs declare scope in frontmatter using **git pathspec syntax** — the same syntax `git add` understands.

```yaml
# state/handoffs/<workstream>/handoff.md frontmatter
workstream: scoped-safety-commits
scope:
  - plugins/agent-coordinator/**
  - docs/plans/scoped-safety-commits.md
  - state/handoffs/scoped-safety-commits/**
```

The `scope:` values are `git pathspec` expressions (supports `**` globstar, `!negation`, `:(glob)` prefix). The helper validates pathspecs at parse time and rejects malformed expressions before attempting staging.

### 6. Agent Prompt Self-Containment

Executor (`executor.md`) and all reviewer/planner agents carry their own "Commit Discipline / Do Not Commit" prose. Subagents see only their dispatch prompt — project CLAUDE.md is invisible to them. This means the rule must be embedded in the prompt itself, not assumed from context.

**The self-contained prose is a NO-GIT block, not merely "do not commit."** A stalled executor that runs a bare `git stash` (no pathspec) on a shared tree sweeps a sibling session's uncommitted edits and loses them on a tangled `pop` — a strictly worse failure than an errant commit. Every write-capable executor brief therefore carries an ironclad NO-GIT block: no `stash` / `checkout` / `reset` / `add` / `commit`; a dirty shared tree is NORMAL, ignore unrelated files; if blocked, STOP and report rather than reaching for git. Recover a swept edit non-destructively with `git checkout stash@{0} -- <files>` and keep the stash as a backup rather than popping it.

### 6b. Scoping a Commit Never Requires Mutating the Working Tree

**When a file you must edit also carries a peer's uncommitted changes, the mechanism is a pathspec, never a revert.** In order of preference: (1) commit by explicit pathspec and leave the peer's hunks dirty — the index and worktree disagreeing on OTHER files does not affect your scoped commit; (2) if you genuinely cannot proceed with their changes present, stash only their path with provenance noted in the message, never a bare revert or checkout, so the content stays recoverable; (3) stop and report, and let the EM decide. Never check out, restore, or hand-revert a hunk you did not author.

**The revert-vs-stash asymmetry is the whole rule: a revert destroys content that exists nowhere else; a stash only relocates it.** A dispatched executor told "commit only paths you authored" on a shared tree achieved that by REVERTING a peer session's two uncommitted hunks in a file it also needed to edit, and never restored them — the peer's in-flight refactor was destroyed outright, with the executor's own commit looking clean and tests passing.

**Corollary for the dispatching EM.** "Commit only paths you authored" is an incomplete instruction on a shared tree — it states the goal and leaves the mechanism to the agent, and the agent will reach for whatever makes the tree look clean, including a revert. Name the mechanism (pathspec) and the prohibition (never revert, restore, or check out a peer's hunks) together, in the same breath, in every dispatch brief touching a repo with concurrent sessions. When reviewing an agent's run-report, treat any mention of reverting/restoring/cleaning the tree as a finding to check, not a housekeeping detail.

### 7. Agent-ID Linkage

The original touch-tracker linked file edits to the **dispatching session** via the `CLAUDE_SESSION_ID` sentinel. Probing exposed two flaws: (1) subagents have no `parent_session_id` in their PostToolUse JSON, so the hook could not associate a subagent's edits with the EM that dispatched it; (2) sibling SessionStart events overwrite the last-writer-wins sentinel, so the resolved session id can drift mid-flight.

The fix uses `agentId` (durable, opaque, mechanical — `^[a-f0-9]{12,}$`, lowercase hex, 12+ chars) as the linkage key. **Shape caveat:** the hex shape holds for UNNAMED dispatches only; named Agent-Teams teammates use the `name@session-<short>` shape (e.g. `orchestrator@session-abc12`), which does NOT match `^[a-f0-9]{12,}$`. Format guards in `track-dispatched-agents.py` and `track-touched-files.py` must accept both patterns to link named-teammate dispatches correctly. Two mechanical writers, no executor cooperation, no LLM-driven recording, no env vars:

**EM-side hook** — `track-dispatched-agents.py` (PostToolUse on the `Agent` tool). Reads `tool_response.agentId` (camelCase) and writes:

```
.git/coordinator-sessions/<em-sid>/dispatched-agents.txt   # list of agentIds
.git/coordinator-sessions/.agents/<agentId>/em-session-id.txt   # back-pointer
```

**Subagent-side hook** — modification to `track-touched-files.py`. Reads `agent_id` (snake_case, top-level — note asymmetric casing) and appends edited paths to:

```
.git/coordinator-sessions/.agents/<agentId>/touched.txt
```

**Atomic back-pointer write** — temp+rename: `echo "$SESSION_ID" > "${EM_BACKPOINTER}.tmp.$$" && mv ... > "$EM_BACKPOINTER"`. Read-side soft-recovery: empty/malformed `em-session-id.txt` → empty `em_sid` from `head -1` → membership check fails → agent dir silently skipped. No commit-time failure.

**Read path at commit time.** Build `em_candidates`: own resolved session_id PLUS any other live (PID-alive) session id via the new `cs_live_session_ids` helper (one sid per line, no headers). Enumerate `.agents/<agentId>/`, read `em-session-id.txt` back-pointer, check membership. Append matched agents' `touched.txt` to `do_scoped`'s `my_touched` array. **Deliberately NOT applied in `--scope-from` mode** — declared scope is exhaustive (Issue C contract).

**Reaper.** `cs_reap_agents` runs alongside `cs_reap_stale`: any `.agents/<agentId>/` whose `touched.txt` mtime is older than 24h is archived to `${base}/.archive/.agents-<aid>-<date>`. Bounds index growth.

**Namespace.** `.agents/` (leading dot), not `_agents/` — 4 of 6 `${base}/*/` iterators already skip `.archive` via the existing leading-dot convention, so `.agents/` inherits 4 skips for free .

**Burn-in ledger.** A burn-in ledger carries one row per successful default-mode dispatch+commit cycle: `| cycle | commit-sha | date | dispatched-agent-count | notes |`. Doctrine strike on the troubleshooting "helper misidentified your session" note requires 5 cycles (replacing the fuzzy "one verification session" wording).

### 8. `--expected-branch` Gate — **SUPERSEDED by M4**

> **SUPERSEDED.** This section describes a carve-out that let `agents/executor.md` self-commit
> under a deterministic branch guard. Per the PM's commit-model ruling (the subagent
> commit model — AC6), subagents do not commit at all: the executor writes/edits and reports
> back, the EM commits. The coordinator engine's M4 PreToolUse guard (`coordinator_core/bash_guards/`) denies
> any `git commit` — plain or via `coordinator-safe-commit` — that resolves to a Sonnet/Haiku
> subagent context, deleting the em-only-gate branch rather than bypassing it. The
> `--expected-branch` bypass this section documents is removed with it. Left in place, not
> deleted, for the decision trail — see **SC-DR-006**/**SC-DR-008** below and M4.

Probe 0.2 confirmed there is **no autonomous HEAD-mutating code** in the coordinator scripts: zero `git checkout`/`switch`/`reset`/`worktree`/`update-ref`. `coordinator-auto-push` is push-only. The session-init hook chain is read-only for branch detection. All `git checkout` instructions in `.md` files are LLM-consumed only. Wrong-branch commits did NOT result from a code-level branch-switch bug. Most plausible cause: shared working tree was on the daily branch at dispatch time (sibling-session checkout), and the dispatching EM did not verify before sending the prompt.

The fix was a deterministic gate on the helper, not a doctrine line.

On a PowerShell host (Shape W — see `coordinator/snippets/resolve-coordinator-bin.md`):

    `& "$env:COORDINATOR_SETTINGS_HOME\bin\coordinator-safe-commit.exe" --expected-branch <name> "<subject>"`

The helper aborted before staging on mismatch, printed reflog entries for both current and expected branches, and emitted:

> Resolution: 'git checkout $EXPECTED_BRANCH' or correct dispatch prompt.

**EM dispatch-prompt convention (historical).** EM captured `git branch --show-current` at dispatch time, included `expected_branch: <current>` in the prompt. Executor passed `--expected-branch <name>` to every `coordinator-safe-commit` call. Doctrine-only / Standing-Order / dispatch-prompt convention alone was rejected — executors are LLM agents, not deterministic processes; only the bash helper failed closed. Post-M4, this whole mechanism is moot — the executor never calls `coordinator-safe-commit` at all.

### 9. Issue C — `--scope-from` is Exhaustive

The original `--scope-from` mode silently subtracted other active sessions' touch lists from the declared scope, mirroring the default mode's cross-session math. That contradicted the workstream-anchored contract: the handoff doc declared scope; subtraction made the actual commit a different (smaller) set. Three changes ship together:

- **Cross-session subtraction removed from `--scope-from`.** Declared scope is exhaustive — what the handoff says, the helper stages.
- **Runtime overlap gate.** If two active sessions claim overlapping paths, surface loudly at commit time. Helper's overlap check is the contract surface; the helper does not silently pick a winner.
- **Out-of-scope dirty files fail loud.** Files dirty in the working tree but absent from the declared `scope:` block abort the commit. Pass `--allow-out-of-scope-dirty` to proceed (logged warning).
- **Default-mode fails closed when >1 live session detected.** Resolve via `--scope-from <handoff>` (preferred) or `COORDINATOR_OVERRIDE_SCOPE=1` with explicit-path staging (emergencies). Single-session default unchanged.

#### Addendum — agent-id linkage scope in `--scope-from` mode

The agent-id linkage introduced by Issue A unions executor-edited files into the dispatching session's scope, but **only in default mode**. In `--scope-from` mode the declared `scope:` block is exhaustive per the Issue C contract: executor-edited files that fall outside the declared scope are deliberately excluded, even when the back-pointer linkage is fully wired. This is intentional, not a bug — see SC-DR-005.

When an executor produces files whose paths weren't predictable at handoff-write time (e.g., dynamically-named outputs), use `--allow-out-of-scope-dirty` to proceed with a warning, or `--include-orphans <pathspec>...` for a structured one-shot claim. A "silently extend declared scope to include executor-claimed files" mode was considered and rejected: the auditability value of exhaustive declared scope outweighs the ergonomic friction. If a workflow consistently hits this wall, the correct fix is either a richer handoff with broader `scope:` globs, or a fresh plan revisiting the Issue C contract — not a silent expansion.

---

## How to Use It (EM-Facing)

Every `coordinator-safe-commit` invocation below is the POSIX-host form; a PowerShell host uses
rung 0 / Shape W instead — see `coordinator/snippets/resolve-coordinator-bin.md`'s precedence
ladder.

### Default scoped commit (post-SC-DR-008)

```bash
git add -- <paths>
git commit -m "<subject>" -- <paths>
```

The trailing `-- <paths>` scopes the commit to those paths regardless of index state. No helper invocation; no session-detection magic; no race window. This is what skill bodies and dispatch prompts should use for scoped commits. The scope guarantee is against a foreign *index* entry (something staged by a sibling) — the pathspec itself reads worktree content, which is a different hazard for an automated op holding its own private `GIT_INDEX_FILE`; see § The trailing pathspec reads the WORKTREE below.

`--scope-from <handoff>` callers must validate `scope:` frontmatter presence before staging — missing/empty `scope:` is a FAIL, not a fallback to staging-all.

### Sweep ceremonies (`--blanket`)

PowerShell (Shape W):

    & "$env:COORDINATOR_SETTINGS_HOME\bin\coordinator-safe-commit.exe" --blanket --invoking-command workstream-start "chore: workstream-start sweep — pre-orientation capture"

Only valid when `--invoking-command` names one of: `workstream-start`, `update-docs`, `relay-protocol`. The helper rejects `--blanket` from all other callers. (`/workday-complete` was removed from the allow-list — it now uses a path-classifier instead of `--blanket`; see § Carve-Outs and Why.)

### Workstream-anchored (handoff/pickup)

PowerShell (Shape W):

    `& "$env:COORDINATOR_SETTINGS_HOME\bin\coordinator-safe-commit.exe" --scope-from state/handoffs/<workstream>/handoff.md "pickup: <workstream> — resume"`

Pulls pathspecs from the handoff frontmatter's `scope:` field. Both bookends (handoff prep, pickup safety commit) use the same declared scope — honest and consistent.

### Dry-run preview

PowerShell (Shape W):

    `& "$env:COORDINATOR_SETTINGS_HOME\bin\coordinator-safe-commit.exe" --dry-run "subject"`

Shows what would be staged and committed. Does not commit. Use to verify scope before important commits.

### Emergency override

```bash
COORDINATOR_OVERRIDE_SCOPE=1 git commit -m "emergency: <reason>"
```

Bypasses scope guard. Logged to `.git/coordinator-sessions/<id>/overrides.log` for audit. Document the reason in the commit body.

---

## Carve-Outs and Why

The following ceremonies use blanket staging by design:

**`/workstream-start`** — fires autonomously ("Do not ask permission") and multiple times per day, so the carve-out's safety does not rest on "concurrent-sweep risk is structurally low, user just initiated the session". The carve-out is safe because **the blanket path subtracts live-sibling-claimed paths by construction**. Before committing, the helper computes a Foreign set — paths claimed by a live sibling session's `touched.txt`, minus the own session's claims, minus agent-claimed paths — and **unstages those paths via `git reset HEAD --`**, leaving them untouched in the sibling's tree. True orphans (dirty files claimed by no live session) are reported, not captured. The subject (`"chore: workstream-start sweep — pre-orientation capture"`) is honest about the sweep intent.

In other words: the blanket path does not sweep the whole tree unconditionally — it sweeps (tree minus sibling claims). `/workstream-start`'s autonomy and frequency are safe because the mechanism is **sibling-safe-by-construction**, not because concurrency is rare.

**`/update-docs`**, **`relay-protocol`** — run serially (one Sonnet executor per ceremony) so the lessons.md:207 concurrent-callers mechanism cannot arise. Also benefit from the sibling-subtract.

**`/workday-complete` is not on the allow-list.** It uses `workday-complete-step2_5-dirty-tree.py`, a path-classifier that does not use `--blanket`.

**`COORDINATOR_BLANKET_ACCEPT_FOREIGN`** means **"skip the subtract, sweep foreign too"** — the deliberate full-sweep escape hatch for operators who explicitly want the old blanket-the-whole-tree behaviour. Setting it acknowledges that sibling-claimed paths will be absorbed under the ceremony's subject.

**Why `/pickup` and `/handoff` are NOT carve-outs:** they're the bookends of a workstream-specific transfer. The handoff doc names the workstream; pickup resumes that work. They run regularly (every session pair), not irregularly. Their commits should narrate the workstream, not sweep whatever happened to be dirty. The original `/handoff:133` instruction ("stage everything, don't try to separate workstreams") was the single most concurrency-hostile line in the codebase and the primary generator of this bug. Both ceremonies now go scoped via `--scope-from`.

**Why the remaining ceremonies and not others:**

- The blanket path now subtracts live-sibling-claimed paths (Foreign = sibling-claimed − own ∪ agent-claimed) before staging, so it captures orphaned loose state without absorbing concurrent work.
- Each is (or runs serially enough) that the lessons.md:207 parallel-caller mechanism cannot arise.
- The subject genuinely describes the action — "sweep / close-out / relay" is honest.

**`git mv` + Edit sequencing in pickup.** `/pickup` Step 2's (Mutate and Commit) frontmatter mutation pattern is: (1) `git mv` handoff to destination, (2) `Edit` the destination file, (3) `git add -- <dest>`, (4) `git commit`. Reversing steps 1 and 2 (Edit-before-mv) stages only the rename: the content mutation stays in the working tree, producing a commit that records the filename change but not the consumed-frontmatter update. The correct verb order is mv → Edit destination → add → commit. (Surfaced by a `/pickup` Step 2 incident.)

**Everywhere else — scoped is the default.** Mid-work safety commits, post-phase commits in pipelines, pickup, handoff prep, session-end mid-day pivots, bug-sweep checkpoints, staff-session phase boundaries, deep-research phase commits, distillation/consolidation safety commits, merge-to-main pre-flights — all stage only the current workstream.

---

## The Deny-Mode Flip — Phase 5 Readiness

The Bash-PreToolUse scope guard starts in warn-only mode. Every warning is logged to `.git/coordinator-sessions/<id>/scope-warnings.log` with: timestamp, session ID, the foreign file, the suspected owning session (or "orphan"), and the EM's resolution (committed anyway / unstaged / asked user).

**Flip predicate — ALL of the following must hold:**

- ≥10 sessions in warn-only mode have completed.
- False-positive rate (warns where the EM concluded the file was legitimately theirs) < 10% across logged sessions.
- Zero unresolved orphan-class warnings in the trailing 7 days.
- Minimum 14-day soak (floor, not the trigger).

**Tools:**

| Binary | Purpose |
|--------|---------|
| `scope-flip-readiness` | Evaluates the flip predicate; reports current session count, FP rate, open orphan warns |
| `scope-soak-enable` | Writes the soak-clock sentinel (records when warn-only mode began) |
| `scope-warning-resolve` | Updates warn-log resolutions (mark a warn as FP or TP after EM decides) |

All three at the plugin's live-install `${CLAUDE_PLUGIN_ROOT}/bin/`

**Retired:** soak instrumentation (`scope-flip-readiness`, `scope-soak-enable`,
`scope-warning-resolve`) deleted as producer-less. The producer, `validate-commit.sh`, was
removed earlier (folded into the coordinator engine's `check_validate_commit` PreToolUse
dispatcher). At the time these tools were retired the strict-mode Check 5 branch they soaked
for genuinely had no port — **that has since changed: strict mode is now live** (see
§ Component 4 above). The retired soak *instrumentation* (readiness/soak-clock/resolve
tooling against the flip predicate below) has not been re-created; the predicate itself is
therefore currently unmeasured, not unmeasurable-in-principle. Preserved above for historical
context on the soak-tooling lifecycle, not as evidence strict mode is unreachable.

**Consequence for the log's resolution column: it is vestigial, and that is a deletion artifact,
not a design.** `check_validate_commit` writes every warn line with the literal
`pending-resolution`; the only thing that ever rewrote that field was `scope-warning-resolve`,
retired in the same sweep. A fleet-wide read found **6197/6197 (100%)
warn lines still `pending-resolution`** — no exceptions, because no writer remains. Do not read
that as 6197 unresolved incidents; read it as an unwritten column. **Ruling: the column stays as an
inert placeholder, and the flip predicate's two resolution-dependent criteria (FP-rate < 10%, zero
unresolved orphan-class warns in 7 days) are unmeasurable until a resolver is re-created.** Keeping
the field costs nothing and preserves the log's shape for a future resolver; deleting it would
silently rewrite the format that every archived log on the fleet is already written in. What must
not happen is a reader — human or predicate — treating the constant as signal. Anything that
consumes this log must ignore the resolution field or fail loud on it, never aggregate it.

**Pre-flip verification:** Before setting `COORDINATOR_SCOPE_STRICT=1`, empirically confirm the Claude Code PreToolUse deny contract — that a non-zero exit code from the hook is recognized as a deny and surfaces a usable message to the EM. Do not flip strict mode without this verification.

**Also verify the false-positive fix landed** before flipping — see § Component 4's
"Do NOT flip … without first confirming" paragraph. Without it, strict mode hard-blocks every
commit touching a dispatched-subagent-only edit, which is common under this project's
fan-out-by-default dispatch doctrine — a session with any executor dispatch would wedge.

**Strict mode activation:**

```bash
# In hook config / session-start env:
export COORDINATOR_SCOPE_STRICT=1
```

Rejection message (verbatim, from `check_validate_commit`'s `_deny()` call):
> "BLOCKED (strict scope): `<path>` is staged but not in this session's touch list — likely owned by `<owner>`.
>
> Unstage it (`git restore --staged <path>`) or, if it genuinely belongs to this session's work, add it to touched.txt first.
> Set COORDINATOR_SCOPE_STRICT=0 to fall back to warn-only."

(The older `COORDINATOR_OVERRIDE_SCOPE=1` bypass documented elsewhere on this page is a
*separate* emergency escape hatch for the scope guard generally — it is not the strict-mode
rejection's own printed remedy, which is the `COORDINATOR_SCOPE_STRICT=0` line above.)

---

## Troubleshooting

**"My new file isn't being staged"**

The touch-tracker hook should have caught any `Write` or `Edit` call. Check whether `.git/coordinator-sessions/<id>/touched.txt` exists and contains the file. If the file is missing from `touched.txt`:

- Verify the hook (`track-touched-files.py`) is active in your PostToolUse hook list.
- If the hook fired but the path is wrong, check that `tool_input.file_path` is resolving correctly for your tool type.
- If the file was created via a Bash command (not `Write`), it won't be in `touched.txt` by design — see next entry.

**"I'm getting a scope warning for a file I touched via Bash"**

Bash edits aren't tracked by the hook — intentionally — and nothing detects them in the hook's place (§ Component 2: the mtime fallback is retired). A Bash-written file is unclaimed by construction; it is *named* in the unclaimed/orphan report, never staged for you. If the file is genuinely yours and Bash-edited, adopt it explicitly with `--include-orphans` (an operator's act, never an agent's — SC-DR-022):

**Preferred — audited, overlap-checked:**

In a single-EM environment (one live session), PowerShell (Shape W):

    `& "$env:COORDINATOR_SETTINGS_HOME\bin\coordinator-safe-commit.exe" --include-orphans <path> "subject"`

In a concurrent-EM environment (multiple live sessions), combine with `--scope-from`:

    `& "$env:COORDINATOR_SETTINGS_HOME\bin\coordinator-safe-commit.exe" --scope-from <handoff.md> --include-orphans <path> "subject"`

The helper resolves the pathspec, checks the runtime overlap gate (first claimant wins), writes
an audit log at `.git/coordinator-sessions/<id>/orphan-claims.log`, and annotates the file with
`(orphan-claimed)` in `print_summary`. One-shot: does not append to `touched.txt`.

**Fallback — when `--include-orphans` is unavailable (older helper version):**

    git add <path>
    `& "$env:COORDINATOR_SETTINGS_HOME\bin\coordinator-safe-commit.exe" "subject"`

The explicit `git add` preloads the index; the helper proceeds from there. Use this only when
the `--include-orphans` flag is not yet available — it lacks the overlap gate and audit trail.

**"Helper says scope is empty"**

Your session hasn't touched any files via tracked tools. Check:

- Does `.git/coordinator-sessions/<id>/touched.txt` exist? If not, the session directory wasn't initialized — the hook may not have fired yet (first session with no tracked edits).
- Is the session id resolving correctly? `echo $CLAUDE_CODE_SESSION_ID` (the platform-injected, authoritative source, and the only source — resolution is env-only) — it should match a `.git/coordinator-sessions/<id>/` dir. If it flips between reads, two sessions are live.
- Did you only make Bash-driven edits? Those are never auto-detected — look for them in the unclaimed/orphan report and adopt them explicitly.

**"I'm on a different branch than my session started on"**

Dirty-tree reporting becomes ambiguous across branch switches — the dirty set mixes pre- and post-checkout state. Commit before `git checkout`. If you're already in this state, use explicit `git add <paths>` to be precise, then commit normally.

**"The helper misidentified my session — it's blocking my files and/or sweeping someone else's"** (inverse failure mode)

The session-ownership tracking is asymmetric: it correctly prevents one session from sweeping another's work, but if session resolution misidentifies *your* session (wrong `CLAUDE_SESSION_ID`, stale sentinel file, PID collision, multiple-live-sessions ambiguity), the same machinery that protects against cross-session contamination causes the inverse failure — your own touched files appear "owned by another session" and get excluded from staging, while another session's mtime-dirty files may be swept under your subject.

**Symptoms:** "skipping X — owned by session Y" for files you actually edited; commit succeeds but contains files you didn't touch; staged scope is empty even though you've been writing all session.

**Fix — bypass the helper with an explicit-path commit:**

```bash
git add -- <paths-you-actually-touched>
git commit -m "<subject>"
```

This is the canonical fallback (see `feedback_git_commit_explicit_path.md`). Explicit pathspecs preserve the audit-trail discipline the helper exists to enforce — you're naming exactly what's yours — without depending on session-ownership lookup. Use this whenever the helper's session resolution is wrong and you can't quickly fix it.

`COORDINATOR_OVERRIDE_SCOPE=1` is the wrong tool here: it disables scope-checking entirely (and would happily commit other sessions' files). The override is for genuine emergencies; explicit-path is for misidentification.

**A directory pathspec is not a scoped commit — `git add <directory>` stages peer files too**

`git commit -- <paths>` correctly scopes what gets *committed*, but that scoping happens after
staging, not before it. `git add <directory>` (e.g. `git add cross-repo/inbox`, `git add
state/handoffs`) stages **everything dirty under that directory**, regardless of who touched it. On
a shared tree with concurrent sessions, "everything dirty under `state/`" is never just yours. Two
observed instances in one session: `git add cross-repo/inbox cross-repo/archive` swept 18 in-flight
archival moves belonging to other sessions — the delete halves landed in the commit while the
archive-copy halves stayed untracked, briefly leaving memo content live only in the working tree
with no committed counterpart; `git add state/handoffs` swept a peer's mid-flight frontmatter write
plus a second archival deletion with the same untracked-archive-half gap. Both were repaired
in-session by committing the missing add halves — the near-miss is the lesson, not the damage.

**Rule: stage explicit files, never a directory, on a shared tree** — `git add a.md b.md`, never
`git add state/`. Prefer letting `git commit -- <paths>` do the staging in one step so there is no
separate `git add` call to over-scope. When a sweep does happen, repair the **whole** move, not the
half you noticed: an archival move is two halves (delete + archive-copy), and committing the delete
without the add strands the content as untracked — check that every deleted path has a *tracked*
counterpart, not merely an on-disk one.

**Verify commit scope by SHA, not by `HEAD`.** Checking `HEAD` for scope violations after the fact
is itself unreliable on an active tree — `HEAD` has moved by the time you look, because peer
sessions commit on top of yours within seconds, producing false positives. `git show --name-only
<my-sha>` against the SHA your own commit actually produced is the only honest check.

After committing, if you can identify the root cause (e.g. the session sentinel pointing to a dead session), fix it so the helper works on the next commit.

**"Was my file reverted, or is it genuinely uncommitted?" — read HEAD-markers vs worktree-markers**

After a concurrent sibling stash / hard-reset, a file you edited may be missing from disk. Diagnose which case you're in by comparing whether HEAD carries your change (H) against whether the worktree does (W):

- `H>0 / W=0` = **reverted-committed** — your change is safely in HEAD, only the worktree was reverted; restore it with `git checkout HEAD -- <file>`.
- `H=0 / W>0` = **real uncommitted work** still on disk — keep it and commit immediately before the next sweep takes it.

This tells you whether to restore from git or to protect a live edit, rather than re-doing work that already landed or discarding work that hasn't. Commit each verified executor batch the instant it verifies (per-batch explicit-path commit) so the `H>0/W=0` case is the common one — never hold verified-but-uncommitted work in a shared tree waiting for a combined commit.

**Recovering a stalled executor on a shared branch: hunt the parity gap, not the overlap.** Start with `git log merge-base..HEAD` plus `git show --stat <unfamiliar-sha>` to learn what a sibling actually committed while the executor was stalled, then diff what SHOULD exist against what's committed — both halves of every parity pair (e.g. a `.sh`/`.ps1` counterpart, a schema plus its migration). The gap is the task, not the overlap the two sessions share; the overlap is already safe. Revert any out-of-scope creep a stalled executor added while it was stuck, rather than carrying it forward as if it were intended work. (Source: `state/lessons.md:133`.)

**"Resolvers always fall through to the `.current-session-id` sentinel even when running inside Claude Code"** (fixed)

Root cause: The four resolvers (`coordinator-safe-commit`, `coordinator-write-review-trail.py`, `coordinator-session-loe.py`, `cs_claim_handoff`) checked `CLAUDE_SESSION_ID` — a variable no platform version actually exports. The correct variable is `CLAUDE_CODE_SESSION_ID`, which Claude Code 2.1.150+ injects into every tool subprocess. With the wrong name checked, resolution always fell through to the last-writer-wins `.current-session-id` sentinel, making multi-session contention invisible to the fast-path.

Fix: `CLAUDE_CODE_SESSION_ID` inserted as the first resolution source above the sentinel in all four resolvers (a follow-up commit). Test suites require `env -u CLAUDE_CODE_SESSION_ID` to cover fallback paths because the test runner itself runs inside a Claude Code session.

If you are on an old coordinator version and the sentinel is racing: verify with `echo $CLAUDE_CODE_SESSION_ID` from a Bash tool call — if it prints a value, the resolver should pick it up. If the resolver still falls through, the fix is not yet installed; run `/coordinator:install` to update.

**Performance note — `cs_live_session_ids` 170× speedup**

If session-start or commit feels slow (~30s), the likely cause is the old `cs_live_session_ids` implementation: it called `_cs_read_meta_field` (sed/jq subprocesses) and `_cs_iso_to_epoch` (date/python subprocess) per session directory — ~600ms/dir on Windows Git Bash, ~29s total with 250+ accumulated dead dirs.

The rewrite: one Python invocation globs every `meta.json`, parses all in-process via stdlib `json` + `datetime.fromisoformat`, and emits TSV. The bash layer applies the elapsed filter and `kill -0`. Startup cost paid once. Expected timing: 28.9s → 0.17s.

Accumulated dead session dirs compound this. `cs_reap_stale` and `cs_reap_agents` are wired into the session-init hook chain with a 12h `.last-reap` marker gate — they clean automatically on each boot without taxing it. If you accumulated dirs before this was wired, the first `/workstream-start` after the fix performs a one-time sweep.

CRLF gotcha on Windows: Python text-mode stdout writes `\r\n`; bash `read` strips `\n` only, leaving `\r` in the last TSV column. This breaks arithmetic. The rewrite strips CRLF from the last column explicitly.

**"I need to bypass for an emergency"**

```bash
COORDINATOR_OVERRIDE_SCOPE=1 git commit -m "emergency: <reason>"
```

Document why in the commit body. The override is logged to `.git/coordinator-sessions/<id>/overrides.log`.

**"Session reaper archived my active session"**

Reaper criterion requires all three: `inactive_for > 24h AND no PID in meta.json is alive AND no commits referenced this scope in last 24h`. If it archived a live session, check the PID in `meta.json` — if it was stale (process died), the reaper acted correctly. Reinitialize: the helper will recreate the session directory on next use.

---

## Concurrency Edges

-> Relocated to [`concurrency-safety-patterns.md`](concurrency-safety-patterns.md).

## Plugin Distribution Note

The upstream plugin source lives in the doctrine-authoring repo, resolved via the standard `--plugin-dir` mechanism. All structural files (touch-tracker hook, `coordinator-safe-commit`, the engine's `check_validate_commit` extension) sync to the upstream source — other machines pulling this plugin pick them up on next reinstall. The wiki guide (`docs/wiki/concurrent-em-git-operations/scoped-safety-commits.md`) and memory entries live in the consuming project's user tree and do NOT sync upstream by design. This file is not part of the plugin distribution.

---

## Related Artifacts

| Artifact | Path |
|----------|------|
| Touch-tracker hook | `${CLAUDE_PLUGIN_ROOT}/hooks/scripts/track-touched-files.py` (native successor to an earlier shell-script implementation) |
| Commit helper | the coordinator engine's `coordinator/bin/coordinator-safe-commit` |
| Session lib | `coordinator_core.session` (native successor to an earlier shell-script implementation) |
| Sibling: branch discipline | [`daily-branch-discipline.md`](./daily-branch-discipline.md) — enforces commit *location* (branch); this page enforces commit *content* (files). Both hooks share the PreToolUse Bash matcher. |

---

## Decision Records

**SC-DR-001 — Bash writes claimed where the command names its own sink**

*Problem:* Should the hook read Bash tool calls to detect write effects (heredocs, redirections, `tee`, etc.)?

*Decision:* Yes, for sinks the command literally names, and only those. Extraction from the caller's own command text makes no attribution inference — a target the command states is that session's write — so the soundness objection that once closed this rule does not reach it. Coverage is partial by construction and under-claiming; the residue is enumerated in the pre-commit `unclaimed` bucket rather than left invisible, which is what makes partial coverage honest instead of falsely confident. A missed shape is a coverage bug, not a doctrine question.

*Still rejected, unconditionally:* any detector that infers authorship from timing — a PostToolUse mtime scan, a pre/post `git status` delta. Those answer an attribution question that has no sound answer on a shared tree, and a false claim on a peer's path is strictly worse than no claim on your own.

*Alternatives considered:* Total exclusion (the prior rule — its premise, that a partial catalog would carry false confidence with nothing to check it against, does not hold now that the `unclaimed` bucket is reported before the commit decision). Requiring explicit `git add` for all Bash-driven edits (retained as the fallback wherever extraction is silent, documented in Troubleshooting).

**SC-DR-002 — `/handoff` and `/pickup` are not carve-outs**

*Problem:* Should handoff/pickup use blanket staging since they're "transition" moments?

*Decision:* No. They're workstream-specific by definition. The handoff doc names the workstream; the `--scope-from` flag uses that declaration. Making them carve-outs would reintroduce the audit-trail bug at precisely the highest-traffic moments. The former `/handoff:133` instruction ("stage everything, don't try to separate workstreams") was the primary generator of the bug and was reversed in Phase 0.

*Alternatives considered:* Carve-out with "honest" subjects (rejected — doesn't solve concurrent contamination). Per-session branches (rejected — too heavyweight for regular use, and on a shared checkout a branch belongs to the tree, not the session. Worktrees are not the escape hatch either: they are banned fleet-wide at the tool seam. Parallel work is separated by disjoint file scope, which is what scoped staging enforces).

**SC-DR-003 — Warn-only soak before deny-mode flip**

*Problem:* How do we know the scope guard's false-positive rate before committing to blocking mode?

*Decision:* Signal-gated flip: ≥10 sessions in warn-only, <10% FP rate, zero open orphan warns in 7d, 14d minimum floor. Flip on meeting the predicate — not on calendar expiry alone. `scope-warning-resolve` tool tracks EM resolutions per warn-fire.

*Alternatives considered:* Immediate strict mode (rejected — unknown FP rate could block legitimate commits). Calendar-only gate (rejected — session volume may be low, predicate more meaningful than duration).

**SC-DR-004 — Agent-id linkage uses durable agentId, not parent_session_id**

*Problem:* How to associate a subagent's edits with the dispatching EM when subagent PostToolUse JSON has no `parent_session_id` field?

*Decision:* Use `agentId` (opaque, mechanical, durable per Probe 0.3 — 12+ char lowercase hex). (Named-teammate shape: `<name>@session-<short>`. Falsified for named Agent-Teams teammates: the hex-only shape does not match named-teammate ids; guards must accept both patterns.) Two mechanical writers (EM-side + subagent-side hooks) and a back-pointer file. No executor cooperation, no LLM-driven recording, no env vars.

*Alternatives considered:* Original Option 1 (parent_session_id from PostToolUse) — falsified by Probe 0.1, no parent pointer in subagent JSON. Env-var threading — not propagated. Sentinel-only resolution — overwritten by sibling SessionStart (Issue C surface).

**SC-DR-005 — Agent-id union skipped in `--scope-from` mode**

*Problem:* Should the agent-id read path apply to `--scope-from` (workstream-anchored) commits as it does to default-mode commits?

*Decision:* No. Per the Issue C contract, declared scope is exhaustive — out-of-scope dirty files fail the commit. Implicitly unioning agent-id-touched paths into a `--scope-from` commit would contradict that contract and reintroduce the silent-scope-drift bug at the workstream-transfer surface.

**SC-DR-006 — `--expected-branch` is helper-side, not doctrine-only — SUPERSEDED by M4**

> **Superseded, not deleted.** Per the PM's commit-model ruling (AC6, the subagent
> commit model) and the coordinator engine's M4 enforcement gate, executors do not commit at all — this
> decision's premise (that *some* executor-side commit path needs a deterministic branch guard)
> does not hold. Kept here for the decision trail; do not cite as current doctrine.

*Problem:* Wrong-branch commits from agents whose dispatching EM didn't verify branch state. Doctrine alone hadn't held.

*Decision:* Add `--expected-branch <name>` as a hard gate inside `coordinator-safe-commit`. Helper aborts before staging on mismatch.

*Alternatives considered:* Standing-order convention in agent prompts — rejected, executors are LLM agents and forget. Pre-dispatch verification by EM only — rejected, trust the deterministic surface, not the cooperative one.

**SC-DR-007 — Doctrine strike requires 5 burn-in cycles**

*Problem:* When can the troubleshooting note about "helper misidentified your session" be removed from the wiki?

*Decision:* After 5 successful default-mode dispatch+commit cycles logged to a burn-in ledger. Replaces the original fuzzy "one verification session" wording.

**SC-DR-008 — Default/fallback inversion: plain git is the default, helper is for sweep ceremonies + executor branch-gate — carve-out (2) SUPERSEDED by M4**

> **Carve-out (2), the executor branch-gate, is superseded, not deleted.** Per the PM's
> commit-model ruling (AC6) and the coordinator engine's M4 enforcement gate, `agents/executor.md`
> does not commit — it writes/edits and reports back, the EM commits. The `--expected-branch`
> bypass this carve-out names has no caller left. Carve-out (1), the sweep-ceremony `--blanket`
> allow-list, is unaffected (those are EM-driven ceremonies, not subagent self-commit). See
> § 8 above and M4.

*Problem:* Three rounds of patching `coordinator-safe-commit` (SC-DR-001…007) did not converge. New failure modes appeared within weeks of each round:

- 2026-05-04 — session-detection inversion: helper attributed Session A's explicitly-staged files to a concurrent session B and absorbed two of B's orphan files into A's commit (`feedback_safe_commit_unreliable.md`).
- 2026-05-06 — parallel-executor concurrent-commit absorption (`lessons.md:207`, the absorbing commits): 4 of 6 simultaneous `coordinator-safe-commit` calls bundled into one commit; 46 unrelated dirty files from concurrent workstreams swept under one bug-fix message.
- 2026-05-08 — `--scope-from` fallback race (`lessons.md:43`): documented fallback (`git add -- <paths>` + plain commit) is non-atomic; a 14-file index was swept by a concurrent commit between the `add` and the `commit`.
- 2026-05-13 — silent-no-op recurrence #2 (`coordinator-improvement-queue.md` line 7): helper printed "files I'm leaving alone" and exited 0 without committing or signalling failure.

The PM-accepted empirical rule (`feedback_safe_commit_unreliable.md`) was already plain-git-as-default; doctrine had not caught up. Twelve+ skill/command/hook/pipeline call sites still invoked the helper as their primary commit path, none of them in a regime where the helper's touched-files heuristic actually fit.

*Decision:* Invert the default. **Plain `git add -- <paths> && git commit -m "<subject>" -- <paths>` is the doctrinal default for scoped commits.** `coordinator-safe-commit` is reserved for:

1. **Sweep ceremonies (`--blanket`):** `/workstream-start`, `/update-docs` (Phase 0, 8b, 9), `pipelines/relay-protocol.md`. Each runs a single executor serially per ceremony — the lessons.md:207 concurrent-callers mechanism cannot arise. `--blanket` gate accepts `--invoking-command ∈ {workstream-start, update-docs, relay-protocol}`. (`/workday-complete` is not on this list — it uses `workday-complete-step2_5-dirty-tree.py` and does not use `--blanket`.)
2. ~~**Executor branch-gate (`--expected-branch`):** `agents/executor.md` only, preserved per **SC-DR-006** — only the bash helper fails-closed on wrong-branch; LLM executors are non-deterministic and cannot enforce branch gating via doctrine alone.~~ **SUPERSEDED by M4 (the PM's commit-model ruling) — the executor does not commit, so this carve-out has no caller.**

Raw `coordinator-safe-commit "<subject>"` (no flags) is deprecated.

*Cross-references:* SC-DR-002 (exhaustive-scope contract now lives in plain-git callers via path-list enumeration from handoff frontmatter `scope:` block — git-pathspec syntax works directly with `git add`). SC-DR-006 (executor branch-gate carve-out preserved). SC-DR-007 (troubleshooting-note burn-in supersession: the inversion makes the note's "helper misidentified your session" rationale moot — non-sweep callers do not touch the helper).

**A scoped `git add` does not make the commit scoped — the pathspec belongs to the commit, not only the add, and this binds the dispatching EM hardest.** Scoped-commit doctrine reads as a rule about `git add`, which trains attention onto the add step; a correctly-scoped add followed by a bare `git commit` still commits the whole shared index, because a bare commit reads the INDEX, not what you just added to it. On a solo tree the two are indistinguishable, so the habit survives untested until a busy tree punishes it. Verified incidents: an EM-side bare commit intended for 2 files absorbed a concurrent executor's fully-staged 1462-insertion cluster under an unrelated subject — the EM had authored the explicit-pathspec rule into its own executor briefs and violated it EM-side, which is why this binds the EM hardest: the EM commits while N executors hold staged work. Separately, `git add <2 files> && git commit` (no trailing pathspec) intended 2 files and captured 12 — ten review-trail waivers from another session's chain close plus a peer's in-flight plan edit  — with no clean undo available, since reverting hunks you did not author is itself forbidden (§ Scoping a Commit Never Requires Mutating the Working Tree above). Put the pathspec on BOTH halves: `git add -- <paths> && git commit -m "<subject>" -- <paths>`.

**Corroborating incidents, same class, with recovery and guard-improvement findings.** Three further instances of the identical scoped-add-then-bare-commit sweep, each adding something the earlier ones didn't:

- A scoped `git add` followed by a bare `git commit` committed 63 files (4 own + 59 a peer had staged seconds earlier). Recovery: `git reset --soft` plus re-staging, verified byte-identical against the peer's original hunks — but the peer had already pulled the bad commit, so it survives in history under the wrong message regardless of the local repair.
- The same shape swept 60 pre-staged peer paths, including a backwards archive-to-inbox rename that un-archived 49 memos in HEAD. The Bash-PreToolUse scope guard (§ Component 4) fired correctly on the call and was read as noise: it warns identically on the safe pathspec-commit form and the unsafe bare-commit form, because it describes the INDEX state, not the COMMAND shape — it cannot tell "committing worktree bytes for named paths" apart from "committing whatever the shared index holds." The distinguishing signal (a trailing `--` pathspec in the Bash command's own argv) is available to the guard at hook time and is not read. **This is a concrete, fixable guard improvement, not just a doctrine restatement:** Check 5 should classify on argv shape before warning, so a correctly-scoped commit stops tripping the same advisory as the sweep it is meant to catch.
- The sharpest statement of the class: "a scoped commit" is used ambiguously in conversation for both `git add --pathspec` (does NOT protect the following commit) and `git commit -- pathspec` (DOES protect it), and the ambiguity resolves wrong at exactly the point of use. **A pathspec on the commit is a per-commit shield, never a repair** — it protects the one commit it's attached to; the phantom (the foreign staged content) stays armed in the index until that path re-enters some commit, so "I passed a pathspec once" does not mean "I'm safe from here on." In this incident a concurrent peer's unrelated commit swept an executor's uncommitted edit, caught only by `git-commit-agent`'s own subject-vs-payload mismatch check — no scope guard fired. Nine cross-repo memos were separately swept the same day by six different sessions, the same ambiguity recurring independently each time.
- Cross-repo recurrence, same shape twice on the engine repo/doctrine repo pair intended a 2-file commit and landed 3 — a live peer's staged `coordinator_core/session/scope.py` (83+/17-) rode along; the pre-checks verified zero deletions on the two intended paths only and never inspected what else was already staged in the shared index. It recurred at a later `workstream-complete` close: `git add -- <5 named paths>` then a bare `git commit -F -` took 14 files, sweeping 7 chain-ancestry-waiver records a peer chain had staged moments earlier. Left committed rather than reverted (additive provenance only, no peer content modified — reverting would have churned a shared branch for no material gain). Notable near-miss shape: the `wsc-tail --stage-paths` guard had already refused a directory pathspec from the *same session* minutes earlier for exactly this reason — the mechanised guard covered the ceremony's own staging surface, and the EM then reproduced the failure one layer out, in its own hand-run git.

The remedy across all three is the one already stated above — pathspec on both `add` and `commit`, every time, never "once per file" — but the guard finding (second bullet) is worth separating out: the scope guard's blanket warn-on-any-foreign-staged-path posture is itself why EMs learn to skim past its warnings, which is a false-positive problem this page's own § Component 4 / § Deny-Mode Flip sections already track for a different reason.

*Open derivative work (not in SC-DR-008 scope):*

- Silent-no-op fix in helper: HEAD-unchanged sentinel + `if ! git commit ...; then echo FAIL; exit 2; fi` wrapper on all commit-attempting paths (`do_scoped`, `do_scope_from`, `do_override`, `do_blanket`, orphan-claim subpaths).
- pytest harness for hooks + helper (coord-improvement-queue line 272).
- Session-detection substrate rebuild — would be required only if the helper is ever re-promoted to default; demote avoids the need.

**SC-DR-009 — Session-id resolution: `CLAUDE_CODE_SESSION_ID` not `CLAUDE_SESSION_ID`**

*Problem:* Four resolvers checked `CLAUDE_SESSION_ID`, which no Claude Code version exports. The platform's actual variable is `CLAUDE_CODE_SESSION_ID` (available since Claude Code 2.1.150 for tool subprocesses). Resolution always fell through to the `.current-session-id` sentinel — a last-writer-wins file that races under concurrent sessions.

*Decision:* Insert `CLAUDE_CODE_SESSION_ID` as the highest-priority resolution source in all four resolvers. The sentinel remains as Priority-2 fallback for pre-2.1.150 deployments.

*Alternatives considered:* Removing the sentinel entirely (rejected — backward compatibility with old Claude Code). Making env-var mandatory and failing loud if absent (rejected — breaks pre-2.1.150 installs).

*Test discipline:* Test suites covering fallback paths must `env -u CLAUDE_CODE_SESSION_ID` to suppress the injected session ID — otherwise the test runner's own session short-circuits the fallback paths under test.

## Committing the Union When Hunk-Isolation Is Unavailable — Dual-Credit and PM-Relay

-> Relocated to [`tracked-machine-local-corruption-incident.md`](tracked-machine-local-corruption-incident.md).

## SC-DR-010 — Path-Scoped `git add` Does Not Scope Hunks Within a File

-> Relocated to [`tracked-machine-local-corruption-incident.md`](tracked-machine-local-corruption-incident.md).

## SC-DR-011 — Shared Registration/Index File: Absorbed Edits Can Ship an Untracked-Import HEAD

-> Relocated to [`tracked-machine-local-corruption-incident.md`](tracked-machine-local-corruption-incident.md).

## SC-DR-013 — A `git checkout HEAD` Discard Can Resurrect via a Later `git stash pop` Into a Publish

-> Relocated to [`tracked-machine-local-corruption-incident.md`](tracked-machine-local-corruption-incident.md).

## SC-DR-012 — A Pre-Commit "No Stray Staged" Check That Prints But Doesn't Halt Is Theater

-> Relocated to [`tracked-machine-local-corruption-incident.md`](tracked-machine-local-corruption-incident.md).

### SC-DR-014 — Unambiguous-command-class PreToolUse blocks skip the Phase-5 soak gate

-> Relocated to [`tracked-machine-local-corruption-incident.md`](tracked-machine-local-corruption-incident.md).

### SC-DR-015 — The trailing pathspec is a proxy for scope, valid only while index and worktree agree

-> Relocated to [`tracked-machine-local-corruption-incident.md`](tracked-machine-local-corruption-incident.md).

### SC-DR-016 — The deny-from-day-one class is the self-contained oracle, not the command string

-> Relocated to [`tracked-machine-local-corruption-incident.md`](tracked-machine-local-corruption-incident.md).

## Exec-Bit Mechanics — Windows `core.fileMode=false` and Pathspec Commit Hazards

-> Relocated to [`concurrency-safety-patterns.md`](concurrency-safety-patterns.md).

## SC-DR-018 — A Whole-Tree `git stash` Is a Destructive Op Against Every Live Peer

-> Relocated to [`gitattributes-lfs-carve-outs.md`](gitattributes-lfs-carve-outs.md).

## SC-DR-017 — Check 7's "no signal" premise is retired; the solo bare-commit exemption must consult Check 6's touch-list comparison

-> Relocated to [`gitattributes-lfs-carve-outs.md`](gitattributes-lfs-carve-outs.md).

## SC-DR-019 — Exposure Under a Refusal Is Duration × Dirty-Set; Shrink the Set, and Make the Pathspec Prove Its Provenance

-> Relocated to [`resolves-commit-trailer.md`](resolves-commit-trailer.md).

## SC-DR-020 — A positional pathspec on `git commit` is explicit scope; the `--` separator is disambiguation, not the guarantee

-> Relocated to [`resolves-commit-trailer.md`](resolves-commit-trailer.md).

## SC-DR-021 — A claim may be self-reported, but only of writes that ACTUALLY happened; an intended `surface:` is not a claim

-> Relocated to [`ahead-direction-reconciliation-protocol.md`](ahead-direction-reconciliation-protocol.md).

## SC-DR-022 — Orphan adoption is an operator's answer to a refusal, never an agent's default; the (d2) residual resolves in the adoption direction

-> Relocated to [`ahead-direction-reconciliation-protocol.md`](ahead-direction-reconciliation-protocol.md).

## SC-DR-023 — The unscoped-tree-operation guard: scope predicate, false-positive boundary, and the deny/advisory split; and the deploy-window contradiction resolved through it

-> Relocated to [`ahead-direction-reconciliation-protocol.md`](ahead-direction-reconciliation-protocol.md).

## SC-DR-024 — Audit every SANCTIONED bypass caller, not just the guard: warn-on-stderr before an irreversible sweep is theatre

-> Relocated to [`ahead-direction-reconciliation-protocol.md`](ahead-direction-reconciliation-protocol.md).

## Field rules

- **Co-land a shared file a peer left uncommitted when hunk staging is unavailable.** If the file loads clean, commit it whole with a message naming both changes; never strip the peer's hunks.
- **A red full suite on a shared branch: attribute before self-blame.** Group failures by file, confirm each failing test's subject is outside your scope, and verify your own slice green in isolation.
- **After pickup on a shared branch, check that HEAD builds.** A peer's broad add can commit your new import/mount lines without the new module; your tree stays green while HEAD is broken and `git status` shows nothing.
- **A directory pathspec is not a scoped add.** `git add -- <dir>` stages every untracked file beneath it; enumerate paths from `git diff --name-only` / `git status --porcelain`.

## Plan `writes:` entries feed the wave commit pathspec

A plan-task row's `writes:` list decides what its wave commits, so repairing one has two limits:

- **Never just strip a trailing separator from a directory-shaped entry.** A bare directory such as `state/memo-outbox/sent` still names no file, and the spine's shape check does not catch it. Name the files, or use `writes_under:` when a tool picks the names at run time.
- **Never set `writes: []` on a row that may write.** `commit_pathspec` excludes such a row from its wave's commit, so any file it did write is left uncommitted.

_Source dated 2026-09-11; only its names were checked against current code._
