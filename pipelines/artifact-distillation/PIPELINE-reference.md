# Artifact Distillation — Pipeline Reference

> Detail sections moved out of `PIPELINE.md` to keep it within its size cap. Each section below is the full text of the same-named `PIPELINE.md` section; `PIPELINE.md` carries a stub pointing here. Read only the section the current step needs. The mandatory phases (2, 2.5, 3a, 5) are inline in `PIPELINE.md`; their subagent-side residue is at the end of this file.

---

## Scripted vs judgment

The EM runs `distill_mechanical.py prepare` before the Workflow and `finalize` after it (`commands/distill.md` § Execution vehicle). Scripted, no agent: input and shard load, deterministic topic-key clustering, source-hash, candidates, promote, verify-citations, archive moves, scratch drop, index regen. `prepare --pointer-index PATH` (JSONL `{path, heading, start_line, end_line, tag}` per line; a malformed line exits 2) leaves nuggets whose source path the index lists out of synth, sends the rest judge-only, and carries a `pointer_index` note in every synth payload. A repo whose single launch exceeds the launch budget is sharded: prepare writes `prepared-NN.json` per shard (a set of synth payloads, at most 3, never splitting a cluster across shards) plus `shards.json`; the Workflow fires once per shard, `finalize` takes one `--manifest` per shard and merges them into `merged-manifest.json`, and leg 2 resumes shard 0's run only. Coverage and disposal run once, after the merge. A repo that fits keeps the single `prepared.json`.

### Judgment sites

An agent runs only at these sites; each is prose or classification that needs a model.

- Logs-first plan triage (Haiku), when the prepared batches cite plans
- Nugget scan (distill-writer, Haiku) only on the `args.batches` route with no `args.prepared`; on the prepared path no scan runs, because prepare gives every file it reads one fate (`prepared.classifiedFiles`): lifted nuggets or a recorded file fate
- Synth: at most 3 single-turn, no-tool schema calls on `coordinator:distill-synth`, one prepared synth batch each (the model classifies nothing and reads nothing)
- Judgment corpus and per-cluster judgment mining
- Contradiction detection, escalation (Opus) and fidelity check
- Phase 3d deletion manifest
- Citation-repoint apply
- Artifact re-entry
- Phase 0 reality-check scout and handoff outlier scouts (EM-dispatched, outside the Workflow)

Curated clusters (`distill.write_curated_clusters`) stay an accepted input to the grouping.

### Lift and classification rules

- **One classifier.** `artifactClassOf(path, logRoots)` in `distill-harvest.workflow.js` returns `intake | triage-only | completion | plan | live-plan | cross-repo memo | handoff | unrecognised`. Plan triage (`planPathsOf`) and the Phase 3d class check (`enforceIntakeAndClass`) both call it, so a path has one class in every phase. Top-level `archive/plans/` and `archive/specs/` are `plan` (delete-eligible); `docs/plans/**` and nested archive plans/specs are `live-plan` (triage input, PRESERVE with its own `live-plan` reason, never a delete cohort). `cross-repo/archive/`, `archive/cross-repo/` and `state/cross-repo/archive/` are `cross-repo memo`. The `triage-only` directories equal `_TRIAGE_ONLY_DIRS` in `distill_mechanical.py`.
- **Plan triage status.** When plans exist and every one was prepared, `plan_triage.status` is `skipped-all-prepared` with the admitted plan count; `skipped-no-plans` means no plan was admitted.
- **Tasks skip.** The lifter never lifts an H2 titled `Tasks` or `Task spine`, nor any fenced `yaml plan-tasks` block; a plan whose only content is the spine records an EPHEMERAL file fate. Design, decision and what-I-learned sections lift per sub-bullet.
- **Historical stamp.** In a plan whose frontmatter `status` is `implemented`, a nugget from an H2 titled Problem or Background carries `historical: true`; `synth_inputs` copies it into the synth entry, and synth lands it only as a dated historical note, never as a present-tense claim.

---

## Phase 1: Artifact Scanning (Haiku, parallel)

**Model:** Haiku. **Dispatch:** All batches simultaneously.

One Haiku agent per batch. Each agent reads every artifact in its batch and extracts structured "knowledge nuggets."

**Input types:** `docs/plans/*.md` (canonical specs) and scaffolding stubs in `tasks/<feature>/stubs/`. **`archive/handoffs/*.md` is not an input type** — handoffs are not a knowledge source; they get the bounded outlier scan in Phase 0 and never enter a Haiku batch.

**Nugget types:**

- `[DECISION]` — a choice that was made. Include optional `superseded_by:` field if a later artifact in the same batch reverses this decision.
- `[SUPERSEDED]` — a decision or pattern explicitly reversed in a later artifact. Tagged with the reversing artifact reference. These are NOT extracted as active knowledge — they exist so downstream agents can detect contradictions rather than silently presenting outdated guidance.
- `[KNOWLEDGE:{system}]` — architecture, patterns, conventions, gotchas. The `{system}` tag matches architecture atlas system names where possible.
- `[EPHEMERAL]` — task lists, agent logs, "next session should..." → no lasting value
- `[AMBIGUOUS]` — can't classify with confidence → surfaced for Sonnet judgment in Phase 2

**Format awareness:** Haiku receives format hints per batch from Phase 0. YAML frontmatter in artifacts is parsed as metadata (dates, status, branch info), not classified as prose knowledge.

**Per-batch digest and guide subset (workflow vehicle):** a batch from `distill.workflow_input` may carry `digestPath` (a per-file digest the scan agent reads first, opening an original only when the digest is not enough) and `relevantGuides` (the ranked wiki guides this batch may check, project-rag when present, lexical otherwise). `distill_mechanical.py prepare` carries both through into `args.prepared` untouched, and `distill-harvest.workflow.js` renders them in place of the full slug list; a batch lacking them renders the full list as before. Nugget `source` and `file_fates` still name the original file paths, one fate per file, and Haiku still classifies.

**Guide lookup routing.** The scan brief and `agent-prompts/phase-1.md` send guide and wiki lookups through project-rag (`project_symbol`, `project_semantic_search`, `project_file`, plus the guide outline from `coordinator_core/distill/guide_index.py`); Grep and Glob are the fallback only after two project-rag errors.

"Haiku catalogs; it does NOT synthesize or judge. Completeness matters more than analysis."

---

## Phase 1.5: Scout Quality Gate (Haiku, parallel)

**Model:** Haiku. **Dispatch:** One per batch, all simultaneously.

One Haiku agent per batch verifying Phase 1 output.

**Checks:**
- Nugget count > 0 per artifact
- Template compliance (required fields present for each nugget type)
- Spot-check 3 file path references per batch against actual filesystem

**Verdicts:**
- **PASS** — all files covered, templates compliant, paths verified
- **THIN** — coverage gaps (>20% of files missing entries) → re-dispatch Phase 1 for that batch
- **FAIL** — systematic template violations or >50% path misses → skip batch, note the gap

**DISPATCH:** Open `agent-prompts/phase-1-5.md`. Copy the **Phase 1.5: Haiku Quality Gate Prompt** verbatim. Fill in:
- `[BATCH_NUMBER]` — batch number
- `[BATCH_FILES]` — the original file list from Phase 0's batch table (ground truth for coverage check)
- `[PHASE1_SCRATCH_PATH]` — path to the Phase 1 scratch file for this batch
- `[SCRATCH_PATH]` — `state/scratch/artifact-distillation/{run-id}/batch-{N}-phase1.5-qg.md`

Instruct each agent in its prompt to use Read, Write, and Glob (Glob for path verification spot-checks). (The Agent tool has no `tools` parameter — tool guidance goes in the prompt.) Dispatch with `run_in_background: true`.

**Scratch verification:** Verify all expected QG files exist before proceeding to Clustering.

---

## Phase 3c: DIRECTORY_GUIDE.md Assembly (Coordinator, mechanical)

**Model:** Coordinator (no subagent). **Runs after:** `distill-harvest.workflow.js` returns, before Phase 4 — despite its number, Phase 3c is deliberately NOT a mid-chain stage inside the Workflow. Phase 3d (which the Workflow does run, immediately after Phase 3b) does not consume Phase 3c's output, so no EM turn is needed between them; Phase 3c stays a post-Workflow, pre-Phase-4 coordinator step because it is already mechanical and needs no agent.

The coordinator reads Phase 2 scratch frontmatter + Phase 0 wiki inventory and writes the `DIRECTORY_GUIDE.md` index table directly. This is index construction, not judgment — no subagent dispatch needed.

**Ordering rule:**
- Alphabetical-by-guide-filename within each section.
- Sections appear in the order already present in `docs/wiki/DIRECTORY_GUIDE.md`.
- New sections (if any) append at the end.
- No reordering of existing rows beyond what new-guide insertion requires.

**Inputs the coordinator reads:**
- Phase 2 scratch files — frontmatter lists any new guide names produced
- Phase 3b dedup output — canonical wiki page names for the DIRECTORY_GUIDE.md table
- Existing `docs/wiki/DIRECTORY_GUIDE.md` — current table rows preserved, new rows inserted alphabetically
- Existing `docs/wiki/*.md` and `docs/decisions/*.md` filenames — the canonical on-disk name set for the new-guide collision check below

**Fuzzy-name overlap check on NEW-guide proposals.** For every new guide name in the Phase 2 frontmatter, compare its filename stem against every existing `docs/wiki/` / `docs/decisions/` filename stem. Flag a **near-duplicate collision** when stems match after normalizing (strip `-shape`, `-design`, `-v2`, date prefixes, and pluralization; case-insensitive; or one stem is a prefix/substring of the other with ≤4 trailing chars difference — **but apply the prefix/substring rule only when the shorter stem is ≥8 characters**, so short distinct stems like `auth` vs `author`/`oauth` do not trip a false collision, while `onboarding-flow` vs `onboarding-flow-shape` still does). Example: proposed `onboarding-flow.md` collides with existing `onboarding-flow-shape.md`. For each flagged collision, do NOT silently create the new guide — surface it in the Phase 3c preview under a `## New-guide collisions (PM decision)` heading with both names and a one-line recommendation (merge into existing guide vs. confirm genuinely distinct). The collision is reported in the Phase 4 summary — **it adds no halt and never blocks auto-proceed.** This is the duplicate-guide gate — detect-then-surface, never detect-then-silently-create (coordinator/`CLAUDE.md` § Implementation Standards — "detect-then-silently-pick is a footgun").

**Output manifest:** The coordinator writes a `directory_entries:` YAML manifest alongside the preview, at `state/scratch/artifact-distillation/{run-id}/phase3c-manifest.yaml`. Schema:

```yaml
schema_version: 1
directory_entries:
  - topic: <text>
    wiki_path: <path>
    summary: <text>
    status: <text>
```

`status` values: `new` (guide created this run), `updated` (existing guide with new sections), `existing` (unchanged entry carried forward). The manifest is the machine-readable source-of-truth for Phase 5 Apply-Agent B's bookkeeping slice. The prose preview at `phase3c-directory-guide-preview.md` is generated FROM the manifest for PM review at Phase 4 — the manifest is authoritative; the preview is the human-readable derived view.

**Output:** Updated `DIRECTORY_GUIDE.md` preview written to `state/scratch/artifact-distillation/{run-id}/phase3c-directory-guide-preview.md`. This is coordinator-written — included in the Phase 4 summary.

---

## Coverage Gate (Coordinator, mechanical — retired the former Phase 2.7-QG Haiku wave)

**Model:** none — mechanical JS, no agent dispatch. **Runs:** in-process, inside
`distill-harvest.workflow.js`, immediately after Wave 2 (the Workflow's synth stage, the
resumable-Workflow equivalent of Phase 2) succeeds — before the in-Workflow Phase 2.5
(`judgment-mining-2-5`) stage.

**Retired: the former "Phase 2.7-QG" Haiku ×M-per-cluster wave.** The check is a pure set-diff —
each cluster's returned `dispositions:` nugget IDs vs. its assigned nugget IDs from the
Clustering/Consolidation output — with no semantic interpretation (set membership only). That is
exactly the shape of work a dispatched Haiku agent adds zero judgment to and only adds cost,
latency, and nondeterminism (an agent can misread its own scratch file); doing the diff as free
JS in the Workflow script removes all three.

Finalize derives each nugget's disposition from the ops' cites: cited (`ADD_SECTION`), `JUDGED:<reason>` (a valid `nugget_reasons` entry, or its topic's `no_ops_reason` when nothing
landed there), or `uncited`. `distill_measure` reports three-way coverage as separate numbers:
`covered_by_ops`, `covered_by_judgment` and `uncited_in_op_topic` (plus `uncited_in_noop_topic` and
`unreturned`; the five sum to `assigned`); `covered` stays as `covered_by_ops`. The Workflow logs
`covered/total` nugget counts plus the gap topic keys every run, whether or not any gaps exist (no silent caps).

**Gaps:** a nugget no synth op cites and no reason covers is reported `uncited` and carries to the next run; no
gap-synth call dispatches. A `[DECISION]` nugget lands as a wiki op; one no op cites is `uncited` like any other, and the run does not halt.

---

## Artifact-Level Send_Back Re-Entry (folded into the Workflow — off the default path)

**Model:** Sonnet, `coordinator:distill-synth` (no tools). **Gate:** runs only with `args.reentry: true`
and `phase_3d_deletion_manifest.status` `ran`. Without it every `SEND_BACK` row resolves `BLOCKED`, the
reason naming re-entry as off the default path, and no `artifact-reentry` agent is dispatched.

`findCoverageGaps`' shape lifted from nugget level (§ Coverage gate, Clustering Interstitial
above) to artifact level: Phase 3d's `SEND_BACK` disposition means "not yet harvested, not
settled" — carrying it forward unresolved is the exact defect this gate exists to close.

Each round: compute the current `SEND_BACK` set, cut each original synth payload down to the page
topics holding those artifacts' nuggets, and dispatch one `distill-synth` call per such payload. The
returns are synth returns (ops, nugget reasons), never page writes: the run returns
them as `reentry_manifest` (the `promote_manifest` shape) and `distill_mechanical.py finalize --manifest
<reentry_manifest> --no-scratch --no-archive` splices them through the same cite-checked path as the
promote manifest. No re-entry row resolves `DELETE` in-run: a row with returned ops is `BLOCKED`
"pending finalize of reentry_manifest"; one with no page-topic nugget or no returned op is `BLOCKED`
naming that.

**Same three properties as the nugget-level Coverage Gate:**
- **No silent caps.** Every round logs covered/total (settled vs. still-`SEND_BACK`) whether or
  not any `SEND_BACK` rows remain, before dispatch decides whether to run.
- **A re-harvest failure is caught and logged**, never a run-blocking halt — a batch cluster
  whose call fails to return leaves its artifacts `SEND_BACK` for the next round (or the cap
  below), the same non-fatal degrade the Coverage Gate's `unresolved_gap_clusters` gives.
- **Bounded re-entry.** Capped at `SEND_BACK_REENTRY_CAP` (2) rounds. An artifact still
  `SEND_BACK` after the cap becomes `BLOCKED`, naming the cap and the original missing-citation
  reason as the cause — never a silent `SEND_BACK` carried forward into the next `/distill` run.

**Run completion condition.** A `/distill` run ends only when every in-scope artifact's final
disposition is `DELETE`, `PRESERVE`, or `BLOCKED`-with-a-named-cause. A non-empty `SEND_BACK` set
in the Workflow's returned `phase_3d_deletion_manifest.deletions` at the point this gate finishes
is an **incomplete run** — this gate's bounded re-entry plus cap-to-BLOCKED conversion is what
makes that condition true unconditionally, without requiring a separate EM turn between Phase 3d
and Phase 4.

---

## Subagent-side residue of the inlined mandatory phases

Read only by the subagent or its prompt author (belongs in `agent-prompts/<phase>.md`; recorded for the template-owning row).

**Phase 2 delta format for existing guides** — structured operations, not prose diffs: `ADD_SECTION(after: 'existing_heading', content: '...')`, `UPDATE_SECTION(heading: '...', content: '...')`, `REMOVE_SECTION(heading: '...')`. Unchanged sections are NOT included in the delta, which prevents guide drift. **New-guide creation is proactive, not conservative:** a system tag with ≥3 nuggets and no existing guide must get a new guide, not an appendix to a catch-all; research outputs and executed specs are strong signals even at lower counts. A new guide is a full document in standard format (H1 title, optional TOC, architecture overview, reference tables, cross-references) and is noted in the batch scratch file so Phase 5 can update `docs/wiki/DIRECTORY_GUIDE.md` and `docs/README.md`. Each Phase 2 scratch file opens with a `dispositions:` YAML frontmatter block listing every assigned nugget ID with its operation and target (`agent-prompts/phase-2.md` § Disposition Manifest).

**Phase 2.5 / 3a briefs.** The Workflow builds both dispatch briefs inline (`agent-prompts/phase-2-5-judgment-mining.md` and `agent-prompts/phase-3a.md` document the unchanged guidance).

**Phase 5 apply-agent roles.** Apply-Agent A: for each existing guide in its group with a Phase 2 scratch file, apply the delta operations mechanically; for new guides write the full content from the scratch file; done when every target path in its `dispositions:` entries appears in `git diff --stat`. Apply-Agent B: cross-cutting gotchas, lessons and cross-references flagged by Phase 3a/3b, then `docs/wiki/DIRECTORY_GUIDE.md` (from the Phase 3c manifest) and `docs/README.md`; done when every target path in its manifest entries appears in `git diff --stat`.
