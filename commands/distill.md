---
name: distill
description: "Harvest session knowledge into the wiki."
allowed-tools: ["Read", "Write", "Edit", "Bash", "Grep", "Glob", "Agent"]
argument-hint: "[--dry-run] [--no-delete] [--min-convergence=N] [--threshold-report=\"<line>\"] [path]"
---

# Distill — Artifact Distillation Pipeline

**Limits in force:**
- **Launch from a session opened in the repo being distilled**, with this plugin loaded. `collect` and `check-run` refuse another repo's transcripts.
- **Deletion is on in every repo, on every box.** Run as `--no-delete` only when the resolved engine root has no `coordinator_core/ops/_distill_containment.py`, or `check-allowed` lists `linked_run_folders` and the `checks` in a `coordinator-invoke warp.consumed_cleanup '{"dry_run":true}'` reply lack `containment`: that engine's run-record clean-up can delete through a link, outside the repo.

Extracts knowledge from accumulated session artifacts into wiki entries, trims and archives
canonical specs, deletes scaffolding. Distill purges `<repo>/scratch/` via the `fleet.scratch_hygiene` op (see
Scratch Purge below); per-file disposition of tracked artifacts stays `/workstream-complete`'s
`scratch-disposition-per-file`.

Phase mechanics, the Workflow dispatch contract, gate logic, boundaries and the full Acceptance
Criteria live in `${CLAUDE_PLUGIN_ROOT}/pipelines/artifact-distillation/PIPELINE.md`. Delete-safety
guard schemas live below (they gate an irreversible `git rm`); rationale: the `distill-residue` wiki page.

## Pre-dispatch

**First, before anything reads the repo:** `python3 ${CLAUDE_PLUGIN_ROOT}/pipelines/artifact-distillation/distill_mechanical.py check-allowed --repo-root <repo-root>`.
It runs on any repo the user has not put on `distill.refused_repos`. On any halt, stop and tell the user. When it reports a number above 0, some
documents here are left out: skip the triage doors and every Phase 0 scout, and open no document `prepare` did not list.
When it reports `searches_old_commits: false`, neither you nor any agent runs a command there that shows or compares an old
commit's files, and no plan's outcome is reconstructed from past commits.

`--threshold-report="<line>"` carries the counts already measured: do not probe the threshold again,
and quote the line in the report. The engine caps the total it prints, so call it a minimum, never
the size of the backlog. It is never a path and never limits scope.

For off-box continuation, verify sender scope, prepared and sidecar checksums after transfer, stage scope/sidecars under the same run ID, keep original prepared files outside the destination, and run `distill_mechanical.py rebase-prepared --repo-root <destination> --input-file <transferred-prepared-NN.json> --sha256 <sender-sha256>` per shard; pass the written path as `prepared_path` to `distill.launch_args`.

Freshness is a standing invariant (`A-FRESHNESS-THE-OPERATOR-MUST-REMEMBER-IS-NOT-MAINTAINED`). Before Workflow dispatch, run every check registered for `distill` in `coordinator/skill-preconditions.yaml` and state each verdict in the brief (`on_stale: queue` = one line in brief and report, never a reindex). On Codex, resolve the plugin root before `skill.preconditions`; if `registry_found: false`, retry with `CLAUDE_PLUGIN_ROOT` set to the plugin directory holding `skill-preconditions.yaml`.

## Execution vehicle

No size gate. Script first, bounded previews, never a fan-out over the whole corpus:
bookkeeping is a script; agents run only at the judgment sites in `pipelines/artifact-distillation/PIPELINE.md` § Judgment sites.

The triage doors are `project-rag` CLI verbs resolved through `machine-local get repos.project_rag` (a missing key a typed refusal naming it): since-last-run set `doc-delta --json --since <watermark>`, clusters `doc-topic-groups --json`, ripeness `doc-corpus-digest --json` (alias `doc-ripeness`, paged by `--cursor`/`--limit`). The EM reads them to narrow `<workflow_input_path>` before Prepare. Exit 3 is a named `no-producer` line in the report, and Prepare runs over the unnarrowed input.

1. **Prepare (script):** first `python3 ${CLAUDE_PLUGIN_ROOT}/pipelines/artifact-distillation/mechanical_disposition.py state/scratch/artifact-distillation/<run-id>/input.json <repo-root> --pointer-index state/scratch/artifact-distillation/<run-id>/pointers.jsonl --pointer-page docs/pointer-index/durable-pointer-index.md --sha <HEAD sha> --widen` writes the zero-token pointer index over every non-captured scope row plus every tracked `archive/` and `state/` doc the scope never admits (the deep backlog) and merges it into the tracked page `docs/pointer-index/durable-pointer-index.md` (path, line span, sha, tag; the page is the coverage, never a capture, so commit it with the run); then `python3 ${CLAUDE_PLUGIN_ROOT}/pipelines/artifact-distillation/distill_mechanical.py prepare --repo-root <repo-root> --input-file <workflow_input_path> --pointer-index state/scratch/artifact-distillation/<run-id>/pointers.jsonl` (plus `--cross-repo-dispositions <file>` per cross-repo specialist output) writes `state/scratch/artifact-distillation/<run-id>/prepared.json` (load, clusters, source hashes, candidates). When one launch would exceed the launch budget, prepare instead writes `prepared-NN.json` per shard plus `shards.json` and reports `shards` (path and launch bytes each); there is no `prepared.json`. When sharding cannot fit it either, prepare reports `batches` (each with its own `run_id` and `prepared` or `shards`) and writes `launch-batches.json`; launch, finalize and continue every batch in order, finishing batch k's finalize before batch k+1's. Dropped plan boilerplate sections are in that directory's `dropped-boilerplate.json`.
2. **Workflow (judgment only):** fire `distill-harvest.workflow.js` through `distill.launch_args` with `workflow_script: <coordinator-content-repo>/coordinator/pipelines/artifact-distillation/distill-harvest.workflow.js` and `prepared_path` set to that repo-relative `state/scratch/artifact-distillation/<run-id>/prepared.json` (the op inlines it as `args.prepared`; never a hand-built args file); synth is at most 3 single-turn, no-tool `distill-synth` calls over `prepared.synth.payloads`; it returns a path and counts. When prepare reported `shards`, fire the Workflow once per shard, each through `distill.launch_args` with that shard's `prepared_path` (the op suffixes that shard's launcher and args `-NN`, so shards never overwrite each other); collect each shard with `--prepared <that prepared-NN.json>`. With `batches`, call `distill.launch_args` once per batch, with that batch's `run_id` and its `prepared_path` (or its shards, as above). A `--verdicts` re-run of step 1 on a batched run takes the parent run id and rebuilds every batch, so do it before any batch is finalized. A leg-2 resume re-runs step 1 with `--verdicts <saved distill.curate_clusters return>` and the same `--run-id`, then launches with that `prepared.json` (the return rides at `prepared.curated`); `clustering-and-consolidation.md` § Curated-input channels. Tripwire: A-WORKFLOW-LAUNCH-CHECKS-ITS-AGENT-TYPES-AGAINST-THE-SESSION-ROSTER.
   Omit `leg` on leg 1 (accepted only for continuation).
   **After each Workflow leg, collect:** `python3 ${CLAUDE_PLUGIN_ROOT}/pipelines/artifact-distillation/distill_mechanical.py collect --repo-root <repo-root> --run-id <run-id> --leg <1|2> --transcript-dir <dir the launch printed>`. After leg 2, or a resumed leg 1, repeat `--transcript-dir` for every launch of the run, in order. Always state `--leg`.
3. **Finalize (script):** `python3 ${CLAUDE_PLUGIN_ROOT}/pipelines/artifact-distillation/distill_mechanical.py finalize --repo-root <repo-root> --manifest <manifest_path collect printed>` (sharded: one `--manifest` per shard, merged into `merged-manifest.json` against `shards.json`) splices the synth results (cite-checked; a decision nugget lands as a wiki op, never a record), then runs promote, verify-citations, archive, scratch drop and index regen; exit 1 names the halted phase. It writes `state/scratch/artifact-distillation/<run-id>/promoted.json` and `state/scratch/artifact-distillation/<run-id>/splice-report.json` and names them in its report. Read `home_actions` there: a `rejected` row is a suggestion that did not land. Read `held`: a held finding did not land. Before committing, check every landed claim about code against this repo and the published engine, and cut or correct each that no longer holds (the script checks only that names exist). Read each passage with the whole page it joined and correct whichever side is wrong where they disagree; cut a citation its date line says has no decision record. With `batches`, finalize each batch in order; the parent's watermark reports `batches-pending` until the last one.
4. **Continue (engine op):** `coordinator-invoke distill.launch_args` with `{leg: 2, run_id, repo_root, workflow_script (as in step 2), promoted_path, splice_report_path}` (those two repo-relative paths) writes `launch-args-leg2.json`; sharded, add shard 0's `prepared_path` (or `shard: "00"`) so leg 2 reads that shard's leg-1 args and writes `launch-args-leg2-00.json`. Re-fire the Workflow from it, resuming shard 0's runId only (shards 1..N-1 end at promote-ready and are never resumed). Never hand-compose the leg-2 args. Then collect (`--leg 2`) and finalize once more; if `check-allowed` reported a number above 0, run `check-run` (`PIPELINE-reference.md` § Path bounds) and commit nothing on a halt; Phase 5 reads `disposal-rows.json`. With `batches`, continue each batch from its own `run_id`, in order.

Distill authors `docs/wiki/` only; decision records are the PM's (`survey-cites-distill-authors` tripwire). Route by kind: a spec or requirement goes to a wiki page; a process rule goes to a doctrine, guard or engine change; a gap goes to a memo or a lesson; if unclear, ask the PM.

`Agent` stays in `allowed-tools` for the Phase 0 scouts only. Input channels: `pipelines/artifact-distillation/phase-0-scoping.md` § Call contract and `pipelines/artifact-distillation/clustering-and-consolidation.md` § Curated-input channels.

**No PM gate.** The deletion gate is the delete-safety guards below plus the guard-visible
provenance citation the splice writes, required for every `DELETE` row. Additive knowledge writes (wiki
harvest, distillation-log rows) go direct; Phase 4 is a non-blocking summary and atlas advisory.

**Out-of-scope for all dispatched distill agents:** NEVER run `gh pr create`, `gh pr merge`, `git push origin main`, `gh release create`, or `gh` state mutations beyond pushing the active branch, and NEVER commit to `main` directly; surface merge questions to the EM (`/merging-to-main`).

**Announce at start:** "I'm running `/distill` to extract knowledge from [N artifacts / artifacts
in path] into wiki documents."

---

## Fates

| Artifact | Fate |
|---|---|
| Canonical plan/spec, **RIPE only** | Harvest → wiki, log in `state/distillation-log.md` |
| Enriched stubs, reviewer outputs, integrator triage, docs-checker reports | Delete — recoverable via git |
| Wiki entries | Write/update, provenance frontmatter |
| Archived handoffs | **Not a cohort** — never harvested, never deleted here; bounded outlier scan only (pruning is `/update-docs` Phase 8b) |
| Terminal `state/warp/<run>` run records (`run-outcome.json` present, `halted.json` not `HALT_PARKED`) | Harvest halt causes, findings and outcomes → wiki/lessons, log `DISTILLED`/`PROMOTE`/`EPHEMERAL` = consumed (`PRESERVE`/`SKIP` keeps the run); commit the wiki pages first: a `DISTILLED` run whose row names no committed page is held; `distill.apply_disposal` then calls `warp.consumed_cleanup` itself, no manual step; it keeps the ask files and leaves a shell of `requirements.md` (`WARP-RUN-RECORDS-ARE-HARVESTED-BEFORE-PRUNED`) |
| Batons | Exhaust, never harvest — see § Baton fate below |

**Reading a plan's outcome.** For a canonical plan/spec with a `## Tasks` spine, read `plan-completeness status <plan-path>` (rows-resolved, chunks-reported, divergence rollup; `coordinator/docs/wiki/planning/plan-tasks-mutate-cli.md`); pre-spine plans lacking `## Tasks` fall back to git-log/handoff reconstruction. Before Phase 5, run `"${COORDINATOR_SETTINGS_HOME:-$HOME/.agent-coordinator-settings}/bin/deferral-prose-audit" --plan <path>` (PowerShell: `& "$env:COORDINATOR_SETTINGS_HOME\bin\deferral-prose-audit.exe"`, report-only; `--seed` only on operator-confirmed hits) per implemented spined plan in the cohort (`--plan` bypasses `--since`; exit 2 reports missing coverage without blocking).

**Emitted workflow scripts.** `docs/plans/*.workflow.mjs`, `state/**/fire-*.mjs` and their
receipts (`*.mjs.emitted.json`, `state/**/*.mjs.emitted.json`) are pruned, script and receipt together, by the engine op
`fleet.prune_emitted_output`, which the housekeeping cycle runs:
`python3 -m coordinator_core.invoke fleet.prune_emitted_output "{}" --repo <root>`. It deletes a
finished unit (its plans implemented or abandoned, or its blitz wave landed) and ages out an unowned
one after 7 days; it keeps tracked files, live claims and executing plans. Never hand-delete one.
Untrack a committed one per `AN-EMITTED-WORKFLOW-SCRIPT-IS-NEVER-COMMITTED`.

---

## Baton fate

Batons are a plan's exhaust, never a harvest source — plans are what get wikified. A birth baton
(unpromoted `.git/coordinator-sessions/<sid>/baton.json`) is deleted on a distillation run. A
written baton (continuation, execution, spinoff) survives as cross-reference, keyed on
`deliverable_id`, for an agent working its joined plan — read for how hard delivery actually was
and which items resisted re-derivation — and is deleted with that plan once the plan is
wiki-ified or pruned — keyed on the plan's own disposition, never on the handoff archive. No
baton carries a fate field and no EM decides one. Deletion
mechanism: engine-plane, requested at
`state/memo-outbox/2026-08-21-baton-fate-and-lineage-ruling.md` (C7); rationale and worked detail:
`distill-residue` wiki page.

---

## Arguments

`$ARGUMENTS`, any combination:

- **`--dry-run`** — Phases 0-3d only; deletion-manifest preview, no writes. Additive wiki
  writes are unaffected on a real run either way.
- **`--no-delete`** — applies wiki writes, skips scaffolding deletion and spec trim. The scripts have no such
  flag: pass `finalize` `--no-archive --no-scratch` and never call `distill.apply_disposal`.
- **`--allow-drop`** — bypasses the negative-loss halt this run after EM eyeball confirms no
  semantic loss; logged to the distillation log's Manual Review section.
- **`--min-convergence=N`** — overrides the Phase 2.5 convergence threshold (default 3).
- **`[path]`** — scopes the inventory to a subdirectory.

```
/distill                          # full repo distillation
/distill --dry-run                # preview only, no writes
/distill --no-delete              # extract wiki content, keep source files in place
```

---

## Delete safety (mandatory; opt-out is `--no-delete`; gates an irreversible `git rm`)

**Aggressive by default.** These guards are the COMPLETE disposition-facing eligibility
list — HARD guards only. The Phase 3d script (and anyone editing it) MUST NOT invent additional soft
retain-reasons. Conservatism is opt-in via `--no-delete` (skips disposal entirely for the run),
not the default posture. Rationale and worked evidence: `distill-residue` wiki page.

**Scan success-rate gate — disposal is suppressed on a mass-failed harvest, not just an empty
one.** Before Phase 5 emits a deletion manifest, check Phase 1/2's own per-cohort scan
success-rate (plans/handoffs/memos scanned vs. attempted). A coverage-% floor alone is
necessary-not-sufficient — read terminal status off disk per `cleanup-sweep-hazards.md`
§38/§44, then additionally refuse to build a disposal manifest from a wave where the underlying
scan mass-failed, even if the few artifacts that DID scan look individually delete-eligible: a
throttled run where every plan/handoff/memo scan failed must never still produce a sidecar/memo
deletion manifest built from whatever scraps survived. Below the floor (default: any cohort with
<50% of its Phase 1/2 scan attempts succeeding) ⇒ disposal is suppressed for that cohort this run,
surfaced to the EM as a scan-failure report, not a deletion manifest. This composes with, but does
not substitute for, the Workflow's rate-limit resume (which reduces how often a throttle happens
at all) — this gate is defense-in-depth regardless of whether resume ran.

**Archived handoffs are never delete-eligible here.** Handoffs are not a distillation cohort —
`/distill` neither harvests nor deletes any `archive/handoffs/**` path, and the former four-guard
handoff eligibility list is retired with the cohort. Archived-handoff pruning is owned by
`/update-docs` Phase 8b (`pipelines/update-docs/artifact-pruning.md`).

**Completion records (`archive/completed/**`) and archived plans (`archive/specs/**`) are delete-eligible once harvested; an unharvested one is not.** A record still cited from `docs/` or `tasks/` is first repointed to the wiki page that absorbed its content (`pipelines/artifact-distillation/phase-3d-deletion-manifest.md` § Citation repoint). Each class carries its own guard set; none of the memo-shaped guards (`shipped_in:`, `realized_by`, commitment-closure, `distill_fate` frontmatter) apply:

| Class | Eligible when |
|---|---|
| `completion` | a `docs/wiki/` or `docs/decisions/` file carries provenance citing the artifact (guard 1, on-disk capture — a log row alone does not satisfy it), AND the active-reference check (guard 3) is clear after repoint (the Workflow's `citation-repoint` phase performs the repoint) |
| `plan`, delivered | `status: implemented`, AND the `completion` conditions hold |
| `plan`, never delivered | `status: superseded`, `abandoned` or `cancelled`, AND the active-reference check (guard 3) is clear. Never harvested, so no provenance condition; a citation to a superseded plan is repointed to the plan that superseded it |

An artifact of any other, unrecognised class fails closed.

The four guards below survive as the memo eligibility base:
1. **Extraction-artifact present.** A wiki entry (or an existing record under `docs/decisions/`) cites it via provenance, OR it is
   empirically content-free. A `~/.claude` memory pointer does NOT satisfy this — durable capture
   is in-repo only (`docs/decisions/`, `docs/wiki/`, `state/cross-repo-commitments/`, a canonical
   plan/spec).
2. **`shipped_in:` present.** Missing → KEEP, reason `shipped_in-missing`; do not delete.
3. **Active-reference check.** No live citation across `docs/`, `tasks/`, `archive/specs/`,
   plugin sources, **or any test tree** (provenance-marker tombstones excluded). Test trees are
   named explicitly because a test reads an artifact as a RUNTIME ORACLE, not as a citation: the
   reference is a path string the test opens, so deleting the artifact does not fail the sweep, it
   fails the suite — at an arbitrary later run, with a `FileNotFoundError` naming a path and
   nothing naming distillation. Repointing cannot recover it; there is no file to point at.
4. **Distillation-log row.** ≥8-word domain-prose reason (Phase 5c).

**A cross-repo archive memo is eligible for delete ONLY if all five guards pass** (same 1-4 above,
retargeted to `cross_repo_memo:` provenance and `status: actioned`, plus):
5. **Commitment-closure gate.** Blocked while a linked `state/cross-repo-commitments` entry is
   `status: open` (our record only), OR the memo's disposition is `accepted`/`partial` with an
   absent/unverifiable `realized_by`. Blocked ⇒ BLOCKED — never silently skip.

**The closing report carries no housekeeping decision for the PM.** A tracked-file `git rm` is recoverable; every candidate ends deleted or retained with a named guard, and the report states the outcome, never asks.

These guards gate eligibility *judgment* (dispatch-eligible at Phase 3d) — the resulting deletion
at Phase 5 is EM-only.

**Engine-enforced fate guards (apply-time, both classes, mechanical, class-agnostic — in practice
cross-repo-memo-only since `distill_fate` is a cross-repo-memo field).** Re-run by
`apply_disposal` at delete time, never substituted by a shard's own open/closed judgment:
- **Guard 6 — `check_distill_fate`.** `distill_fate: ratification` refuses deletion unless
  `in_repo_capture` resolves on disk and is non-empty. `ephemeral`/`commitment`/absent pass; an
  unrecognized fate value fails closed.
- **Guard 7 — `check_harvest_provenance`.** `distill_fate: commitment` is blocked from deletion
  unless a `docs/wiki/**` or `docs/decisions/**` file cites it (repo-relative path OR bare
  basename). No-op for every non-commitment fate.

**Negative-spec — mechanical re-evaluation must keep re-running at apply time, never stand in for
shard judgment.** A run that split commitment-loop review across three specialist shards had the
shards' own judgment flag 5 open loops; a separate re-run of `evaluate_candidate_detailed` over
the literal guards found 16 more retains the shards missed. `apply_disposal` MUST keep re-running
this mechanical check on every candidate — a shard's careful-but-meaning-based disposition is not
the same fact as a literal guard pass.

---

## § 5d — Link-heal no-rewrite classes

The broad-sweep path-heal executor (Phase 5d) repoints stale in-repo links after archival moves.
**No-rewrite classes — MUST NEVER be rewritten, regardless of how confidently a path resolves:**

1. **Historical logs** — `state/week-changelog/*`, `wsc/*.json` receipts,
   `review-trail/findings/*` (retired closed corpus). Each is a point-in-time record of what a prior run actually did;
   rewriting its path references retroactively falsifies that record.
2. **Inbox-path provenance** — a path captured to document where an artifact originated, not a
   live reference to be kept resolving.
3. **Bare `source_memo:` basenames** — the recorded basename is itself the point-in-time citation;
   resolving it to a current path destroys what it was pointing at when written.

**The active-ref scope deliberately stops at `docs/`, `tasks/`, `archive/`** (same boundary as the
delete-safety active-reference check above) — link-heal never walks `state/` to "fix" the
no-rewrite classes above, even when a rewrite would technically resolve. Precedent:
`coordinator/docs/wiki/bug-blitz-residue/cleanup-sweep-hazards.md` #45 — an identical point-in-time-record LEAVE class in a
rename context (dated spec/plan filenames are a point-in-time backlink, not a live identity
reference).

---

## Relationship to Other Commands

| Command | When to use |
|---------|-------------|
| `/distill` | Extract knowledge into wiki docs, trim + archive canonical specs, delete scaffolding |
| `/update-docs` Phase 8b | Bulk prune without knowledge extraction, unconditional age-thresholded cleanup |

**Owner of implemented-but-unarchived plans:** a `docs/plans/` plan with `status: implemented`/`shipped` and no counterpart under `archive/specs/**` belongs to `/distill`. Phase 8b keeps it at any age (`pipelines/update-docs/artifact-pruning.md` § One recency rule for plans).

**Prior-art-checker** consults `docs/wiki/codebase-judgment/` (Phase 2.5 output) on every plan
check — cached Opus-tier judgment at Sonnet cost, zero additional wiring.

---

## Scratch Purge

`finalize` runs this drop. `fleet.scratch_hygiene` cadence `distill`, advisory, dry-run first; no local delete fallback:

`& "$env:COORDINATOR_SETTINGS_HOME\bin\coordinator-invoke.exe" fleet.scratch_hygiene '{"repo_root":"<repo-root>","cadence":"distill","apply":false}'`

Re-call with `"apply":true` only when the summary's `capabilities` includes `hold_pending_marker`.
Op absent, capability absent, or error: report the plan or "fleet.scratch_hygiene not yet
available" and continue. Exit 1 is a report section.

## Maintenance Checkpoint

**`git.maintenance` hourly tier.** Fires after PIPELINE.md Phase 5's safety commit, advisory,
non-zero reported, run continues:

`& "$env:COORDINATOR_SETTINGS_HOME\bin\coordinator-invoke.exe" git.maintenance '{"tier":"hourly","repo":"<repo-root>"}'`

Shape W above / Shape A/B POSIX — `snippets/resolve-coordinator-bin.md`. `--repo` flag refused
(`scope='none'`); `repo` goes in the JSON params, not omitted. The op maps `tier=hourly` to
`--task=commit-graph`, never `--schedule=hourly` — no schedule flag appears at this call site.
