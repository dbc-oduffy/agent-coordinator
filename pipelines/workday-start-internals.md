# Workday-Start — Internals Reference

Detail companion to `commands/workday-start.md`. Step numbers refer to that command.

## Step -0.45 — Git-Hook Freshness Self-Heal (why)

On 2026-07-19, commit `af2133e4` ported the script invoked by the deployed
`.git/hooks/prepare-commit-msg` hook from bash to Python. The installer that generates that hook
body (the engine repo's `coordinator/bin/lib/git_hook_install.py`) was already correct — it rewrites a stale hook on
mismatch when run — but nothing re-ran it after the port. The hook only fires at one-time
`repo-setup`, and the 2026-07-15 full-kill-keep-fast-orientation directive removed the SessionStart
boot hooks that might otherwise have self-healed it. Net effect: every commit in this repo was
silently blocked by a stale hook body until the gap was noticed and manually repaired.

The fix invokes the idempotent fleet installer (`coordinator-ensure-hooks-fleet`) once per
`/workday-start` — a per-day PM-invoked ceremony, not a per-spawn boot hook — so a stale or absent
hook self-heals within a day without reintroducing the per-session boot cost the 2026-07-15
directive deliberately killed.

**Fleet-wide, not cwd-only.** The per-repo entrypoint (`coordinator-ensure-prepare-commit-msg-hook`)
heals whichever single repo the ceremony runs in; every other
registered repo then drifts indefinitely, and the drift is silent in both directions — commits stop
being pushed AND stop carrying the `Session-Id` trailer `workstream-complete`'s review-trail
foreign-session guard keys on, so a session's own commits look foreign to its own close. Measured
2026-08-14: 12 of 14 working trees carried a pre-generation `post-commit`, and the
`prepare-commit-msg` leg was stale in every repo including this one. `coordinator-ensure-hooks-fleet`
walks the machine-local registry and heals both hook families in every registered EM tree
(publish mirrors excluded by `_classify_target`).

### The meta-repo `pre-commit` leg (added 2026-08-11)

Same failure class, one hook family later, and worse in its consequences. `~/.claude` was found
carrying a `.git/hooks/pre-commit` whose two gates were guarded `if [ -x "$_helper" ]` against
`plugins/agent-coordinator/coordinator/bin/` paths that stopped existing when the engine moved to
the klabauter mirror. A missing helper under that guard is not an error — it is a skip, so the hook
was present, looked installed, and enforced nothing.

Under it, four unscoped `safety-commit` sweeps landed 12 machine-local files in a meta-repo shared
between a Windows box and a Mac. Two were full `settings.json` snapshots carrying a hook chain of
machine-absolute paths — the payload that repoints the other machine's Bash/Edit/Write at a drive it
does not have, i.e. removes the tools needed to repair it. `project-rag/install-profile.json` proved
the collision was already live: one tracked copy held a Windows venv interpreter *and* a
`/Users/...` binding target simultaneously.

`install_meta_repo_precommit_hook` was already correct — it emits a `# gate-version: N` marker per
gate and rewrites on its absence, and a single re-run healed the stale hook. Its only callers were
`/coordinator:install` and `/coordinator:repo-setup`, both one-shot human ceremonies, so on any
machine set up before an engine move the hook stays dead indefinitely and silently. Step -0.45 is
now that scheduled caller, passing `$HOME/.claude` explicitly so the leg is cwd-independent.

Note the generated gates block on a missing script rather than skipping, which is the property the
two hand-written stanzas lacked; those were removed rather than repointed. A gate whose failure mode
is a silent skip is worse than no gate, because it also suppresses the question.

### Why a named entrypoint, not a `--fleet` flag

`coordinator-ensure-hooks-fleet` is a separate entrypoint rather than a flag on the two per-repo
ones deliberately: their `main()` reads no argv, so `--fleet` would be accepted and silently
ignored — doctrine reading as fixed while still healing one repo of fifteen. Scope belongs in the
name. The `pre-commit` leg is unaffected either way: it names one repo by construction, never cwd.

### Entrypoint name as shipped

The shipped entrypoint is the extensionless `coordinator-ensure-hooks-fleet` (plus a `.cmd` shim on
Windows) under the engine's `coordinator/bin/` in the published engine mirror, the tree every box
resolves. The `coordinator-ensure-hooks-fleet.py` spelling exists only in the engine's authoring
tree, never in the mirror. A runner that resolves the step to the `.py` spelling fails against the
mirror with exit 2 on a missing file; the fix is in the engine's step resolution. Never add a `.py`
alias to the mirror from here.

## Step 0 — Branch Setup (full procedure)

When Step 0 needs branch setup or reconciliation, follow the [branch setup procedure](workday-start-branch-setup.md). It covers main sync, branch precedence, rename, reconciliation, consolidation and push.

## Step 1 — Handoff reconciliation (rationale + procedure)

**Why filter to `ready_to_fire` for the primary actionable list, with `awaiting_gate` always surfaced as its own subsection:** the prior "surface everything" policy presumed the EM grep-walks every handoff to assess readiness — exactly the agentic-grep `deployment_state` is designed to obviate. Sub-second queryability for the actionable list requires a clear filter. The original 2026-05-08 revision hid `awaiting_gate` behind a 14-day staleness gate; empirical use (2026-05-15) showed this buried gated work the PM needed for cross-workstream planning — clear-gate, retarget, or pick-up-early decisions never reached the briefing. Revised behavior: `awaiting_gate` items always surface as a "Gated handoffs" subsection (count + list when present), with a >6-day flag for items where the gate may be stuck. Six days ≈ one working week — long enough to filter normal in-flight gates, short enough to catch ossification. **Archive policy unchanged:** handoffs are archived only via `/pickup` (the atomic archival event), supersession (chain-aware pass), or PM direction — never automatically based on age.

**Why cross-reference completed archive:** handoffs describe *intended* next steps. The completed archive records *outcomes*. A handoff can remain active even after the work it describes has shipped — especially when a different session completed the work without consuming the handoff. The cross-reference catches this, but the PM confirms before archival.

**Why git-reconcile pending items:** the completed archive records sessions that ran `/workday-complete` or `/update-docs` — it is not exhaustive. Executor sessions that commit and exit without ceremony never land in the archive. The git log is authoritative; the archive is a secondary cross-check. Both checks together cover failure modes the other misses.

### Reconciliation procedure (per handoff, before reporting items as actionable)

a. **Git log check:** extract handoff date from filename/header. Run:
   ```bash
   git log --oneline --since="<handoff-date>" --all
   ```
   Scan commit subjects for key nouns from each pending item. A subject clearly matching an item is strong evidence it shipped.

b. **Plan/stub closure check:** for any pending item that references a plan/stub file (`docs/plans/*.md`, `tasks/*/stub.md`, `tasks/*/todo.md`), determine closure via the following sources in priority order:

   1. **Git commit log by chunk-id prefix (preferred, canonical closure signal):** Run:
      ```bash
      git log --oneline -- <plan-path>
      ```
      A subject beginning `<chunk-id>:` (e.g., `C4b-workday-start: ...`) means that chunk shipped. If every chunk named in the plan's `## Tasks` spine has a matching `<chunk-id>:` commit, the plan itself is closed. The plan-body `## Dispatch Ledger` table is retired as a closure-signal source — executors no longer stamp per-chunk completion into plan bodies, so a plan-body `**Status:** Execution complete — pending verification` signal no longer appears here either.

   2. **Git commit log (fallback, broader search window):** Run:
      ```bash
      git log --oneline --since="<handoff-date>" --all
      ```
      A commit whose subject begins with `<chunk-id>:` (e.g., `C4b-workday-start: ...`) indicates that chunk shipped. A commit whose subject references a plan slug or feature name with "complete" / "done" semantics is strong evidence the plan closed.

   3. **Plan-header `Status:` field (EM-authored phase transitions):** The plan's top-level `**Status:**` or frontmatter `status:` field is still valid for phase-level closure (`status: shipped`, `status: complete`, `Status: Shipped`). This field is EM-authored and reflects review / enrichment / execution phase transitions — NOT per-chunk executor stamps. Read it only when the wave-map is absent or the plan has no chunks.

   4. **Stub-file `**Status:**` reads (enricher surface, still valid):** A `tasks/*/stub.md` or `tasks/*/todo.md` whose own `**Status:**` reads `Shipped`, `Completed`, or `Execution complete` is closed — these are enricher-authored stubs whose completion state the enricher writes, not executor-stamped plan bodies.

   > **Why the per-chunk executor stamp is gone:** the prior pattern had executors stamp `**Status:** Execution complete — pending verification` into their own chunk section of the plan body. This pattern was removed as part of the executor-sidecar-flight-recorder migration. Executors no longer stamp plan bodies; that signal is absent from `docs/plans/*.md`.

c. **Drop confirmed-closed items.** Verified-closed items do NOT surface as today's work. Note in the report as _"verified-closed since handoff"_ so the PM sees the reconciliation was done.

**Empirical baseline:** expect 30–60% of inherited items to be already closed. Skipping means the Morning Briefing recommends ghost work.

**Partial-completion claims:** before surfacing handoff items described as "stalled", "unfinished", or "partial", verify against `git log --oneline --all -- <relevant paths>`, the `archive/completed/` log, and live artifact state. The handoff's status is a hypothesis, not ground truth.

**Query the substrate directly.** There is no pre-rendered tracker artifact — the Step 1 queries above are the source of truth for current queue state, run live against git and the handoff/query-record substrate. A rendered snapshot goes stale the moment something ships after it was written; querying live avoids that drift.

## Step 5.5 — Orientation Cache Content Derivation

Generate `state/orientation_cache.md` — a compact, schema-conformant summary the SessionStart hook injects at every boot. **This step does not author the cache directly.** It invokes the shared regeneration routine, resolved via the settings-home forwarder (`snippets/resolve-coordinator-bin.md` Shape A — never a hand-derived `_cc_agent_klabauter` ladder):

```bash
"${COORDINATOR_SETTINGS_HOME:-${CLAUDE_HOME:-$HOME}/.agent-coordinator-settings}/bin/regenerate-orientation-cache" --invoker workday-start
```

The routine is the single source-of-truth derivation. This section documents the **canonical schema** that the routine produces and the verifier (the engine repo's `coordinator/bin/verify-orientation-cache-sync.py`) enforces. Drift from this schema is a verifier failure at `/update-docs` Phase 11b.

**Why a schema, not prose:** four writers (`/workday-start`, `/update-docs`, `/workstream-complete`, `/handoff`) historically patched the cache with free-form sections, and there was no owner for subtraction. The cache accreted prior-session narrative ("publish-repo-topology-sync just shipped...", "the Staff Engineer R1 (9 findings folded)...", "AC7 dogfood waived by PM") that poisoned every subsequent boot. The schema below is the structural fix: every section is either (a) static template, (b) sentinel-regenerated from disk, or (c) absent. No free-form prose anywhere.

### Canonical schema

| Section | Shape | Source-of-truth | Tier |
|---|---|---|---|
| Frontmatter | `generated_by: <slug>` (single word — no parentheticals, no "patched by"), `generated_at: <ISO-8601>`, `git_head_at_generation: <short-sha>` | writer + `git rev-parse` | both |
| `## Project` | 1 line, project name + 1-sentence purpose | static (CLAUDE.md identity line if present, else config) | ceremony |
| `## Trust caveats` | ≤5 lines of `- <one-line caveat>`; **omit section entirely if no detector fires** | filesystem detectors (NOT config). MVP: any `*.uproject` anywhere in repo → UE caveat starting `Unreal Engine project detected (<path>) — do NOT trust your training data on UE5 APIs/classes/Blueprint semantics; verify every claim via mcp__project-rag__* tools or dispatch game-dev:staff-game-dev (the Game Dev Reviewer). This applies to your delegates — restate it in every UE dispatch brief.` Additional framework detectors (Unity, RN, etc.) added as those projects materialise. | ceremony (static — content changes only when the routine ships a new detector) |
| `## Counters` | Lines of the form `- **<label>:** <integer>`; **omit lines where value is 0** | derived from disk: handoffs ready_to_fire, spinoffs ready_to_fire, gated handoffs, bug-backlog depth, local improvement queue depth | ceremony |
| `## Active workstreams` | Name-only list, one per line, max 10 entries; names only — no progress prose, no parenthetical state | `state/workstreams/` | ceremony |
| `## Rechecks due ≤7 days` | One line per recheck marker due within 7 days; **omit section entirely if empty** | glob `tasks/*-recheck-due-*.md`, filter by date in filename | ceremony |
| `## Branch` | 1 line: `<branch> — <ahead>/<behind> vs origin/main`. No narrative. | `git rev-parse` + `git rev-list --count` | ceremony |
| `## Recent commits` | Up to 5 lines of `- <short sha> <commit subject>`; **omit section entirely if empty** | `git log --oneline -5` | ceremony |
| `## Auto-push health` | exactly 0 or 1 line: `- ⚠ <N> unpushed commit(s) on \`<branch>\` — auto-push lagging;[ last failure: <class>;] <action>`; **omit section entirely when the branch is synced** (the common case). Surfaces the otherwise-silent `.git/push-failures.log` lag so a diverged/unpushed work branch isn't invisible for days. work/* branches only. | `git rev-list --count origin/<branch>..HEAD` (>0 is the trigger) + last matching class from `.git/push-failures.log` | ceremony |
| `## Pinboard` | exactly 0 or 1 line of `- <ISO-date> <writer-slug>: <one-line note>`; **omit section entirely if empty**. One-slot only — second mid-session write overwrites the first, never appends. | mid-session writers append-or-overwrite; cleared by every ceremony regen | mid-session |

### Writer tiers

**Ceremony writers** (`/workday-start` Step 5.5, `/update-docs` Phase 10) own full regeneration. Every section is re-derived from source-of-truth. The pinboard is cleared. Out-of-schema sections present in the file are discarded. **This is where bloat dies.**

**Mid-session writers** (`/workstream-complete` Step 2.8, `/handoff` Step 2.9) invoke the **same full regeneration** as ceremony writers — every derived-from-disk section (Project, Trust caveats, Counters, Active workstreams, Rechecks, Branch, Auto-push health) is re-derived identically. The **only** tier difference is the pinboard: ceremony regen clears it; a mid-session regen preserves the existing slot, or overwrites it when `--pinboard` is supplied. So the pinboard is the one slot a mid-session writer authors content into — exactly one line, never appended. There is no mechanism to hand-author free-form content into any other section (the routine derives them all from disk), which is what keeps mid-session bloat out structurally rather than by convention. Pinboard content rule: write a line only when next session start MUST see this and it would otherwise be lost (e.g., a transient surface gotcha discovered this session; a critical blocker context for the picker-upper of a handoff). If you find yourself wanting to write more, that's a wiki edit or a handoff body — escalate to PM. The pinboard is automatically cleared at the next ceremony regen.

### Hard limits (writer-owned, verifier-enforced)

Canonical home is the writer — `coordinator_core.orientation.regenerate_cache` owns
`LINE_CEILING` (plus `WORKSTREAM_MAX`, `WORKSTREAM_BODY_CAP`, `PRIORITIES_MAX`); the verifier
(the engine repo's `coordinator/bin/verify-orientation-cache-sync.py`) imports them rather than
declaring its own independent copy. Line ceiling and byte budget trim in one shared write-time
pass, so `/update-docs` Phase 11b should rarely trip on a compliant cache — it remains a correct
post-hoc check, just no longer the sole enforcement point.

- File length ≤60 lines (measured against the emitter's own output: ~29 lines healthy, 53
  lines realistically-maximal with every section populated — 60 gives ~13% headroom over that
  ceiling; the prior 35 predated `Housekeeping` and `Priorities` below and every compliant
  cache in the fleet was failing it).
- `## Trust caveats`: ≤5 lines.
- `## Active workstreams`: ≤10 lines.
- `## Pinboard`: ≤1 line.
- Counter lines must match `^- \*\*[A-Za-z][A-Za-z0-9 /\-]*:\*\* [0-9]+(\.|$)` — integer terminated. Prose continuation ("— cleared by bug-blitz", "— 4 concurrent-EM additions") is a verifier failure.
- Workstream lines must match `^[0-9]+\. [A-Za-z][^\n]{0,80}$` — name only.
- Pinboard line must match `^- [0-9]{4}-[0-9]{2}-[0-9]{2} [a-z0-9-]+: [^\n]{1,120}$`.
- `generated_by` value must be a single slug — no parenthetical annotation.
- If `*.uproject` is present in the repo, `## Trust caveats` MUST be present and its first line MUST contain `Unreal Engine project detected` (detector-regression guard).

**If `tasks/` directory doesn't exist:** skip cache generation. Not all repos use `tasks/`.

### Boot-time staleness signal (not part of this step — injection-path context)

The cache this step produces is injected at every SessionStart by
`coordinator/hooks/scripts/project-orientation.py`'s `--lightweight` boot path
(`handle_cache_present_boot()`), which is a pure file read with zero regeneration — freshness
still depends entirely on some prior ceremony (this step, `/update-docs`, `/workstream-complete`,
`/handoff`) having run recently enough. Since the 2026-07-15 zero-spawn boot directive removed
the boot-time git-verified staleness check, a cache that predates HEAD by any margin was
re-emitted with no signal at all.

`orientation_cache_staleness_banner()` restores that signal, in the same style as the sibling
repomap/exec-summary banners, at a fixed cost of at most one process spawn: it resolves current
HEAD's full SHA via a pure-Python `.git/HEAD`/`.git/packed-refs` read (zero spawn on the common
path), falling back to a single `git rev-parse HEAD` only if that read fails. It compares the
result against the cache's `git_head_at_generation` by SHA-prefix and reports one of four
states:

- **Fresh** (SHA prefix-matches current HEAD) — no banner.
- **Drifted, within grace** (SHA differs, but the cache's own `generated_at` is younger than a
  grace window) — no banner. This state exists because the async self-heal leg regenerates the
  cache on essentially every boot on an active branch — measured on this branch (2026-07-29):
  22 commits/hour across ~14 concurrent sessions, median 29s between commits — so HEAD has
  almost always drifted since `generated_at` by the time any session boots. Without the grace
  window the banner fired on effectively every boot and was read by nobody, recreating this
  spinoff's own failure mode by a different route (silently-wrong → reliably-ignored). Default
  grace: 30 minutes, tunable via `COORDINATOR_ORIENTATION_STALENESS_GRACE_MINUTES`. A missing
  or unparseable `generated_at` is treated as past-grace, not fresh — unknown age must not buy
  silence.
- **Stale** (SHA differs, and the cache is older than the grace window, or its age is unknown)
  — a banner naming the drift and the remedy (`regenerate-orientation-cache --invoker
  workday-start`).
- **Unverifiable** (`git_head_at_generation` absent or empty — a malformed/hand-edited cache) —
  a distinct banner, neither silent nor claiming STALE on no evidence; staying silent here
  would recreate the exact "presents as current when it isn't" defect this signal exists to
  close. Not subject to the grace window — fires immediately regardless of `generated_at`.

This is a signal, not a regeneration — the cache itself stays stale (or unverifiable) until a
ceremony (or the async self-heal leg) actually re-runs this step.

---

## Step 1.45 — Outstanding Cross-Repo Memos (details)

Helper: the engine repo's `coordinator/bin/workday-start-cross-repo-memo-surface.py`.

**Query.** Glob `cross-repo/inbox/*.md` (git-root-relative), parse YAML frontmatter, filter to memos with `status ∈ {open, reviewed}` and `created >= 2026-05-22` (pre-cutoff memos grandfathered; never surface).

**Line format:**
```
- <created-date> → <to>: <title> — <status> (<age> days) [STALE flag if applicable]
```

**Staleness flags:**
- `[STALE — receiver hasn't read]` — `status: open` AND created >7 days ago.
- `[STALE — action pending]` — `status: reviewed` AND `reviewed_at` >14 days ago (falls back to `created` when `reviewed_at` absent — F5 per code-reviewer review).

**Cap:** ≤8 entries surfaced; if more, ninth line is `(N more — see cross-repo/inbox/ for full list)`.

**Exit semantics:** exit 0 always (empty output on zero qualifying memos; silent skip in workday-start command body).

---

## Step 1.46 — Outstanding Outbox Drafts (details)

Helper: the engine repo's `coordinator_core/workday_start/outbox_drafts.py`.

**Query.** Glob `state/memo-outbox/*.md` (git-root-relative), filter to files with mtime older than `${COORDINATOR_OUTBOX_STALE_HOURS:-24}` hours. Distinct from Step 1.45 — this surfaces sender-side composition state (drafts staged but not sent), not receiver-side inbox state. Mtime-based (not `created:` frontmatter), so a draft repeatedly edited resets its staleness clock.

**Line format:**
```
Outbox draft <topic> staged <N>h ago → <to>  :: <title>
  → send | compose | discard
```

**Offer-shape contract.** The surfacer is awareness-only: it emits the three CLI verbs (`send`, `compose`, `discard`) as the EM's options and never mutates. Lifecycle mutation lives solely in the `cross-repo-memo` subcommands per the `/workstream-start surfaces, /pickup acts` boundary.

**Exit semantics:** exit 0 always (silent on missing `state/memo-outbox/`, empty directory, or all drafts fresh; nudge lines on stale).
