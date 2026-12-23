# Artifact Distillation

> Referenced by `/distill`. This is a pipeline definition, not an invocable skill.

---

## Overview

Distills accumulated session artifacts into evergreen wiki documents (`docs/wiki/`), then deletes the source material. Use after major milestones, when artifact directories exceed ~50 files, in periodic maintenance, or when starting a new project phase. Not for quick cleanups without wiki investment (`/update-docs` Phase 8b, `pipelines/update-docs/artifact-pruning.md`: prune without extracting, runs on every `/update-docs`), single-document review or active-session handoffs. `/distill` extracts knowledge first; Phase 8b prunes raw bulk second.

---

## Scripted vs judgment

The EM runs `distill_mechanical.py prepare` before the Workflow and `finalize` after it (`commands/distill.md` § Execution vehicle); everything except the judgment sites is scripted. Scripted/judgment split, sharding, `--pointer-index` and the lift and classification rules (one classifier `artifactClassOf`, plan triage status, Tasks skip, historical stamp): `PIPELINE-reference.md` § Scripted vs judgment (maintainer reference).

---

## Phase Pipeline — STRICT SEQUENCE

```
Phase 0 (Coordinator) → [Plan triage, Haiku ×1, logs only] → Phase 1 (Haiku ×N, parallel) → Phase 1.5 (script QG, no agent)
  → [Clustering] → [Consolidation, coordinator, mechanical] → Phase 2 (distill-synth ×≤3, single-turn)
  → [Coverage gate, mechanical report from finalize's dispositions, no dispatch]
  → Phase 2.5 (Sonnet ×K, judgment-mining)
  → Phase 3a (Sonnet ×C, parallel by cluster) → [cross-cluster-check] → [Esc: Opus + membership check (script), if needed]
  → Phase 3b (script, no agent) → Phase 3c (Coordinator, mechanical) → Phase 3d (script rows, assembled by finalize)
  → Phase 4 (summary + atlas advisory, no wait) → Phase 5 (Coordinator, apply + delete)

Phase 2.5 through 3d (cross-cluster check and Opus escalation included) are folded into `distill-harvest.workflow.js`, which dispatches them in memory with no EM turn between stages. Phase 3c stays coordinator-mechanical; Phases 4 and 5 stay EM-orchestrated.

Cross-Repo Archive Specialist Branch (Sonnet ×1 or ×N shards, parallel to Phase 1/1.5)
  runs alongside the generic scan, feeds its own dispositions into Phase 3c/3d
```

**Phases MUST run sequentially:** each phase's output shapes the next phase's prompts, so do not begin one until all agents of the current phase completed and their scratch files are verified. The one exception is the Cross-Repo Archive Specialist Branch (disjoint cohort `cross-repo/archive/*.md`, parallel to Phase 1/1.5, converging at Phase 3c/3d).

---

## Phase 0: Scoping (Coordinator, ~5 min)

Moved to [`phase-0-scoping.md`](phase-0-scoping.md) — read it in full before running this step. Call `distill.scope` with `run_id`, and run `distill_mechanical.py prepare --input-file` on its `workflow_input_path` (not `input.json`) and pass the `prepared.json` as `args.prepared` to `distill-harvest.workflow.js`.

---

## Plan Triage (Haiku ×1, logs first, before any plan is read)

**Model:** Haiku, one `coordinator:distill-writer` agent, phase `plan-triage`, between reading `args.prepared` and the Phase 1 scan wave; it takes its candidate plans from the `args.prepared` batches. **Runs only when** those batches cite `docs/plans/` or `archive/**/plans/` paths.

The agent reads the log roots only (`args.logRoots`, repo-relative, never a drive root, never `..`) and never opens a candidate plan; a `probably_not` verdict drops the plan before any scan agent opens it, an unjudged plan is kept, and a failed triage (`plan_triage.status: agent-failed`) keeps every plan and never halts the run; all files triaged out halts `all-plans-triaged-out`. Result shape `plan_triage: {status, candidates, kept, dropped, dropped_plans}`; prompt `agent-prompts/plan-triage.md`.

---

## Phase 1: Artifact Scanning (Haiku, parallel)

**Model:** Haiku. **Dispatch:** All batches simultaneously.

One Haiku agent per batch. Each agent reads every artifact in its batch and extracts structured "knowledge nuggets."

Input types, nugget types (`[DECISION]`, `[SUPERSEDED]`, `[KNOWLEDGE:{system}]`, `[EPHEMERAL]`, `[AMBIGUOUS]`), format awareness, per-batch digest and guide subset, and guide lookup routing (project-rag first; Grep and Glob only after two project-rag errors): `PIPELINE-reference.md` § Phase 1. `archive/handoffs/*.md` is not an input type. Haiku catalogs, never judges.

**DISPATCH:** Open `agent-prompts/phase-1.md`. Copy the **Phase 1: Haiku Artifact Scanner Prompt** verbatim. Fill in:
- `[BATCH_NUMBER]` — batch number
- `[BATCH_DESCRIPTION]` — brief description of the batch (source dir + date window)
- `[BATCH_FILES]` — full list of file paths in this batch
- `[FORMAT_HINTS]` — format notes from Phase 0 (e.g., "frontmatter-bearing markdown", "plain markdown")
- `[SCRATCH_PATH]` — `state/scratch/artifact-distillation/{run-id}/batch-{N}-phase1-haiku.md`

Scout output must conform to § Phase 1 Scout Output Schema (below) — fenced YAML block under each group H2 heading is mandatory.

Instruct each agent in its prompt to use Read, Write, and Glob. (The Agent tool has no `tools` parameter — tool guidance goes in the prompt.) Dispatch with `run_in_background: true`.

**Scratch verification:** Before proceeding to Phase 1.5, verify all expected files exist. Re-dispatch the failed agent once on missing files. If it fails again, skip that batch and note the gap.

---

## Phase 1.5: Scout Quality Gate (script, no agent)

The harvest script checks each scan batch: PASS, THIN or FAIL. THIN and FAIL are retried; a batch still not PASS is a failed batch and its files are SKIP. Checks and thresholds: `PIPELINE-reference.md` § Phase 1.5.

---

## Cross-Repo Archive Specialist Branch (Sonnet, parallel to Phase 1/1.5)

Moved to [`cross-repo-archive-branch.md`](cross-repo-archive-branch.md) — read it in full before running this step.

---

## Clustering Interstitial (Coordinator or Haiku)

Moved to [`clustering-and-consolidation.md`](clustering-and-consolidation.md) — read it in full before running this step. The curated-clusters file whose content rides `args.prepared.curated` is written by `distill.write_curated_clusters`, never composed by hand.

---

## Phase 2: Knowledge Synthesis (Sonnet, parallel)

One `coordinator:distill-synth` call per prepared synth batch. `prepare` packs each topic's curated nuggets, page heading outline and gotcha one-liners into `synth-batch-NN.json` (up to `SYNTH_BATCH_BYTES`, no topic past `SYNTH_TOPIC_TOKENS`) and inlines them as `prepared.synth.payloads`. The Workflow dispatches at most `MAX_SYNTH_CALLS` (3) single-turn, no-tool calls, one payload each, answering that payload's `prepared.synth.schemas[i]` (`SYNTH_SCHEMA` fallback): `topic_key` is an enum of the payload's keys and every cite an enum of that topic's `cite_ids`. Per topic it returns `{section_heading, action: append|new_section, markdown, cites}` ops; a topic with none carries `no_ops_reason` (`nothing-new-vs-page`, `all-nuggets-duplicate`, `insufficient-substance` or `stale-code-state`; a pageless topic cannot answer `nothing-new-vs-page`), and a nugget a landing topic leaves uncited carries a `nugget_reasons` entry `{nugget_id, reason}`. Topics past the third batch are `deferred_topics`, picked up next run. A later `prepare` withholds every nugget an earlier finalize landed or judged while its source file is unchanged (`settled_nuggets`), and packs never-sent nuggets ahead of those sent and left uncited. A system tag with 3+ nuggets and no guide gets a new guide.

**Homing.** A nugget homes by the wiki page its own content names; a path-derived, leading-words, file-stem or fallback tag (`tag_source`) or `uncategorized` never outvotes content and is never a cluster slug. A resolved disk home wins. A scan batch's other nuggets share one `nugget-<batch_id>` topic, each shown up to 3 existing candidate pages; an op lands only on a candidate of every nugget it cites. With none it is judge-only. A stable contract or root cause no candidate fits gets `home_suggestion {wiki_path, kind, title, section_heading, markdown}`, never a no-op reason; `finalize` writes one `home_actions` row each: `spliced` (page exists), `minted` (under `wikiDirs`, named from `title`) or `rejected`. A `per_nugget` topic mints only from synth's `page_title`. No page is named from a path or id, or sits in a decision directory. A claimed defect lands only if its `defect_checks` hold, or as a dated historical note; over a shipped plan (landing commits, else status) planned-fix or broken wording never lands. `prepare` halts `no-writable-topic` when no topic has a page and the repo has no wiki.

**Decision nuggets.** A `[DECISION]` nugget (not `[SUPERSEDED]`) lands as a wiki op on the page whose subject it is; distill writes no decision record. It is `SKIP` only with a reason naming the newer wiki ruling that reverses it, or one starting `FLEET-RULE-OWNED-ELSEWHERE <owning repo or doc>`; any other disposition leaves it folded and sends it back through the Coverage Gate.

The model reads no file. `finalize` first holds back an op whose named file or symbol is gone (report key `held`) and prints a source date under each landed block; it checks only that names exist. Then it splices: it applies the ops to the staged pages, checks every cite against the nugget and code state, scaffolds an H1 and nav for a new page and mints no decision record; `distill_mechanical.py finalize` promotes the staged files (a failure rolls back and halts `promote-failed`; no agent runs promote), then advances the run watermark without committing. The EM commits the finalize-report `commit_paths`.

**Hand-orchestrated path.** Copy the Phase 2 prompt of `agent-prompts/phase-2.md` verbatim, filling `[SYSTEM_TAG]`, `[NUGGETS]`, `[EXISTING_GUIDE_CONTENT]` (or "NEW GUIDE"), `[CANDIDATE_RESTATEMENTS]` (the routing record's `candidate_restatements`, or "none") and `[SCRATCH_PATH]` (`state/scratch/artifact-distillation/{run-id}/topic-{name}-phase2-sonnet.md`). Tool guidance (Read, Write) goes in the prompt; dispatch `run_in_background: true`. Synthesizers write only to scratch, never `docs/wiki/` or `docs/decisions/`. Verify all expected topic files exist before Phase 3a.

**Recovery** for Phases 3a/3b/3d is `resumeFromRunId`, set to the failed Workflow-tool `wf_...` id (never `run_id`), not a manual checkpoint. Resume on the script copy the run started on: a changed `prepare` output or scan brief re-runs the whole scan and leaves the curated map stale (`A-RESUME-ACROSS-A-LOADER-CHANGE-RE-RUNS-THE-SCAN`). The runtime refuses a 1001st `agent()` call, replays included (`A-WORKFLOW-RESUME-PAYS-ITS-REPLAYED-PREFIX-AGAINST-THE-AGENT-CAP`).

---

## Coverage Gate (Coordinator, mechanical — retired the former Phase 2.7-QG Haiku wave)

Moved to [`PIPELINE-reference.md`](PIPELINE-reference.md) § Coverage Gate. A mechanical set-diff in the Workflow; no agent. A nugget no op cites and no reason covers is `uncited` and carries to the next run.

---

## Phase 2.5: Judgment Mining (folded into the Workflow — Sonnet, parallel by topic-cluster)

Mines the run's reviewer sidecars for findings that recur across at least N distinct plans (default `N=3`, `/distill --min-convergence=N`); convergent findings emit `judgment-proposals` for Phase 3b and promotion into `docs/wiki/codebase-judgment/`. Sonnet, one agent per topic cluster, dispatched by the Workflow's `judgment-mining` phase (read-only, no nested sub-agents, the Workflow's own `CONCURRENCY_CAP`). It starts only after Phase 2 and its Coverage Gate complete and finishes before Phase 3a. Procedure, eligibility and shape-matching rules, threshold, proposal format and entry schema: `agent-prompts/phase-2-5-judgment-mining.md`.

**Clusters.** The in-run `judgment-corpus` scout (Sonnet, read-only, one agent) finds reviewer sidecars by `findings_ledger:` frontmatter, joins them to this run's plans and groups eligible findings by claim topic and verdict direction; a caller's `judgmentClusters` input wins and dispatches no scout. The scout is gated mechanically: `distill_mechanical.py prepare` emits `judgmentPrecheck` (sidecar discovery, the `target_plan:`/`plan:` stem join, ledger filtering with `em-rejected`/`suspended` out, distinct-plan count against `min_convergence`, the `docs/wiki/codebase-judgment/*.md` listing), and the Workflow dispatches the scout only when `judgmentPrecheck.dispatch` is true; otherwise it logs the skip and reports `ran` with zero clusters (an absent precheck is no dispatch). Agents keep only claim-topic equivalence grouping, excluding unlabeled mechanical/docs-checker-class findings, matching a topic to an existing entry, and proposal wording.

`judgment_mining.status` is `ran` (input clusters, a skipped scout, or a scout that returned) or `unavailable` (scout failed); `cluster_source` is `input`, `in-run-scout` or `none`; `sidecars_seen` is the scout's count, or the precheck's when it skipped. Proposals stay in memory (`judgmentResults`, appended to `judgment-proposals.md`) and ride the Workflow result to Phase 3b.

---

## Phase 3a: Contradiction Detection (folded into the Workflow — Sonnet, parallel by cluster)

Sonnet, one agent per topic cluster, dispatched by the Workflow's `contradiction-detection` phase. Each agent compares the topics within its cluster (clustered pairwise: coarse topic domains, never exact topic-string equality); `contradictionClusters` (`{clusterTag, topicKeys}`) arrive in the curated return (`args.prepared.curated`) or, for a single-pass caller, the input file, the curated file winning. With neither the phase reports `none`, not `unavailable`; a `topicKeys` entry matching no cluster is dropped and reported in `contradiction_detection.unmatched_topic_keys`. A cluster with fewer than two topics dispatches no agent; the Workflow folds in a zero-contradiction result. The dispatch brief is built inline by `contradictionBriefFor()` (guidance: `agent-prompts/phase-3a.md`).

**Cross-cluster check (mechanical, in-process, no agent).** `findCrossClusterContradictions()` collects every `claim_id` with its cluster/topic pair from all 3a results and flags a `claim_id` recurring across at least 2 clusters with a differing topic pair as a cross-cluster candidate, feeding the Opus path with intra-cluster `unresolvable_contradictions`.

**Opus escalation (conditional, auto-dispatch).** No unresolvable contradictions and no candidates: proceed to Phase 3b with no dispatch. Otherwise the Workflow dispatches one Opus resolution agent (lens: `agent-prompts/phase-3-esc.md`), then the script checks that every flagged claim has an entry with a source. No PM gate: if the Opus agent returns nothing or the membership check reports `FAIL`, the gap is logged in the returned `opus_escalation` object, not a halt; the Phase 4 summary names it and the EM decides on a re-run.

---

## Phase 3b: Decision Nuggets (no agent, no script phase)

A `[DECISION]` nugget lands as a wiki op like any other; finalize's coverage derivation owns it, and one with no op and no reason is `uncited` and carries to the next run. Distill writes no decision record (records are the PM's; `docs/decisions/` only holds citable ones). Route by kind: a spec or requirement goes to a wiki page; a process rule goes to a doctrine, guard or engine change; a gap goes to a memo or a lesson; if unclear, ask the PM. Judgment-mining `new-entry` proposals live in `docs/wiki/codebase-judgment/`.

---

## Phase 3c: DIRECTORY_GUIDE.md Assembly (Coordinator, mechanical)

Coordinator-only, post-Workflow, pre-Phase 4. Writes the `DIRECTORY_GUIDE.md` preview and its `directory_entries:` manifest (`phase3c-manifest.yaml`, `phase3c-directory-guide-preview.md` under the run's scratch directory), and flags near-duplicate new-guide names as a PM decision without halting. When creating or renaming a guide, read `PIPELINE-reference.md` § Phase 3c (rules, ordering, collision check, manifest schema).

---

## Phase 3d: Deletion Manifest (script, no agent)

Moved to [`phase-3d-deletion-manifest.md`](phase-3d-deletion-manifest.md) — read it in full before running this step. `finalize` assembles the rows and leg 2 receives them. The Workflow's `citation-repoint` phase follows and precedes `artifact-reentry`: it repoints `docs/` (not `docs/plans/`) and `tasks/` citations of blocked or deletable records to the absorbing wiki page and re-runs the delete guard, reported as `citation_repoint` in the result (`status`, `probed`, `candidates`, `repointed`, `edited_files`, `still_blocked`).

**Workflow return:** `done` or `phase_reached`, `halted`, `run_id`, `result_path`, `counts`, `load_stats`, `resume_hint`. Agent results stay in the runtime journal; `distill_mechanical.py collect` writes them to `result_path` (`commands/distill.md` § Execution vehicle).

---

## Artifact-Level Send_Back Re-Entry (folded into the Workflow — off the default path)

Moved to [`PIPELINE-reference.md`](PIPELINE-reference.md) § Artifact-Level Send_Back Re-Entry. Runs only with `args.reentry: true`; a `SEND_BACK` set still non-empty at the end of the gate is an incomplete run.

---

## Phase 4: Summary and Atlas Advisory (Coordinator, no wait)

No deletion approval wait: the gate is the Phase 3d provenance citation plus the delete guards (`bin/distill-delete-guard.py`, re-run by `distill.apply_disposal`); Phase 5 follows this summary directly.

Run `bin/check-atlas-watch-drift.py` FIRST (read-only sensor, never the actuator, never blocks): map the run's churn to atlas systems and emit a one-line "good cause to run `/architecture-audit` on `<system>` before deletion" advisory per `DRIFT`/`STALE` system, or an "advisory skipped" line when there is no map. Then report (non-blocking): summary table (pages created/updated, artifacts to delete), the Phase 3d deletion manifest with each DELETE row's provenance citation, the `DIRECTORY_GUIDE.md` preview with any new-guide collisions, and the advisory. **If `--dry-run`:** stop here; do not proceed to Phase 5.

---

## Phase 5: Apply and Clean (Coordinator-orchestrated, Sonnet-applied)

The knowledge-harvest pass over plans in `archive/specs/` not yet logged `DISTILLED`/`PROMOTE` in `state/distillation-log.md` (schema `coordinator/schemas/distillation-log.schema.md`) is committed (step 4) before any deletion (steps 5-6). Deletion runs through `distill.assemble_disposal_manifest` (3d), `distill.stamp_disposal` and `distill.apply_disposal` (step 5: TOCTOU guard check, drain-ordering ancestry check, idempotent replay).

0. **Pre-check:** uncommitted changes outside wiki and artifact directories: warn the PM and offer a separate commit first.
1. **Safety commit:** `"${COORDINATOR_SETTINGS_HOME:-$HOME/.agent-coordinator-settings}/bin/coordinator-safe-commit" --pathspec-from-file <file> --invoking-command distillation "pre-distillation checkpoint"` (PowerShell: `& "$env:COORDINATOR_SETTINGS_HOME\bin\coordinator-safe-commit.exe"`, same arguments). `<file>` lists the dirty paths this run will edit or delete; with none, make no commit. The tree is shared, and a peer's unverified edits would ride along.
2. **Apply by volume.** The coordinator orchestrates and verifies and never types the edits. Dispatch Sonnet apply-agents (Read, Write, Edit only, no further dispatch) over the union of Phase 2 `dispositions:` manifests plus Phase 3b/3d manifests; each agent's done-condition is a file-path set-diff. Count topic-guide targets (existing guides with a scratch file plus new guides): at most 4, one Apply-Agent A (all topic deltas, new guides written in full from the scratch file) plus Apply-Agent B; 5 or more, shard A over ⌈volume/3⌉ agents of 2-3 disjoint guides each (~5-10 min, 15 min ceiling), each prompt naming the other shards' guides out of scope. B (single, never sharded) applies the cross-cutting nuggets flagged by 3a/3b, then `docs/wiki/DIRECTORY_GUIDE.md` (from the Phase 3c manifest) and `docs/README.md` (new guides, promoted research, archived specs, footer timestamp); it runs alongside the A-shards, and re-confirm it captured every new guide if an A-shard is re-dispatched.
3. **Verify by set-diff.** Apply-agents under-count in chat: run `git diff --stat docs/wiki/ docs/README.md` and compare each agent's manifest file-path set with the diff's; manifest paths missing from the diff re-dispatch that agent with the unfinished operations.
4. **Commit additions:** `"distill: add/update N guides"`.
5. **Delete approved artifacts, `.md` only.** `git rm -r tasks/<feature-dir>/` is forbidden. Per manifest entry build the list as `*.md` only (`git ls-files '<dir>/*.md' '<dir>/**/*.md'`, no recursive globs). Read artifact paths from the `artifact_path` field of `disposal-rows.json`, or of a hand run's `deletions:` YAML (never `awk -F'|'` on a prose table); only `disposition: DELETE` rows are eligible, not `SEND_BACK`, `BLOCKED` or `PRESERVE` (`snippets/deletion-list-hygiene.md`). A sibling `deletion_groups:` list (schema_version 2): read `scout_source:`, find the H2 exactly matching `section_anchor:`, take the first fenced YAML block after it and before the next H2, consume its `artifact_paths:` and abort if `len != count`; each path becomes a synthetic `DELETE` row inheriting the group's `reason:`; non-`.md` paths are excluded and appended to `state/distillation-log.md` `## Manual Review` as `EXCLUDED-NON-MD`; a schema_version 1 manifest is consumed flat. Cross-repo `ROUTINE` rows are folded in by the script; confirm no `artifact_path` matches a `COMMITMENT_OPEN` memo, and on a match halt and surface it to the PM. **Pre-commit audit gate:** `git status --porcelain | awk '$1=="D"' | grep -v '\.md$'` MUST return empty; otherwise abort the deletion commit, `git restore --staged --worktree <path>` the strays and report. Research outputs (`docs/research/`, `~/docs/research/`), NotebookLM artifacts (`*-claims.json`, `*-summary.md`, `tasks/notebooklm-*/`) and Pipeline C outputs are never deleted whatever the manifest says.
6. **Commit deletions:** `"distill: remove N distilled artifacts"`.
7. **Update the log:** append every processed artifact, per file path (never directory summaries), to the single `state/distillation-log.md`: row `- <path> -> <disposition>, <fate> (run: <run-id>)`, ASCII `->`, disposition in `{DISTILLED, PROMOTE, EPHEMERAL, SKIP, PRESERVE}`, under `## Run <run-id>`. Append through `"${COORDINATOR_SETTINGS_HOME:-$HOME/.agent-coordinator-settings}/bin/distill-log-append" --log-path state/distillation-log.md --path <artifact-path> --disposition <D> --fate "<fate>" --run-id <run-id>` (PowerShell: `& "$env:COORDINATOR_SETTINGS_HOME\bin\distill-log-append.exe"`), once per artifact; exit 1 means no row was written, never a soft warning. More than a handful: `--batch <file|->` (JSONL `{path, disposition, fate, run_id}`, all rows validated before an atomic write). If the writer is unavailable, a hand-append must match the schema exactly: `<run-id>` only in the trailing `(run: ...)`, any `last_sha` in the fate prose.
8. **Amend the log update** into the deletion commit.
9. **Clean scratch:** `rm -rf state/scratch/artifact-distillation/{run-id}/`.
10. **Reap integrated findings sidecars:** `"${COORDINATOR_SETTINGS_HOME:-$HOME/.agent-coordinator-settings}/bin/reap-integrated-review-findings"` (PowerShell: `.exe`). A targeted reap of the retired `state/review-trail/findings/*.md` sidecars carrying `## Integrator Dispositions` or a `findings_ledger` verified `applied`/`em-rejected`, via `git rm`; never a `state/review-trail/` purge; supports `--dry-run`; runs after step 6.
11. **Reap stale subagent sidecars:** `"${COORDINATOR_SETTINGS_HOME:-$HOME/.agent-coordinator-settings}/bin/reap-stale-subagent-sidecars"` (PowerShell: `.exe`). Reapable: `state/subagent-share/<session-id>/*.md` sidecars of every identity-typed kind, nothing else under `state/`; the gate is session liveness AND/OR an age floor, never `status:` alone, and a `blocked`/`thrashing` carve-out only subtracts. Never build a `status:`-only or mtime-only sweep. Same commit discipline and `--dry-run` as step 10.

Two separate commits (additions, deletions) so wiki content survives a deletion revert. `--no-delete` skips steps 5-8, 10 and 11.

---

## Cost Profile

Moved to [`reference.md`](reference.md) — read it in full before running this step.
