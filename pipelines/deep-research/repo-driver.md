---
description: "EM-fired on a sizing; never fired from a subagent. Pipeline B (Repo Research) as a chatty Workflow — optional Opus survey for holistic orientation, scouts (Haiku for small repos, Sonnet for large) build file inventories, 4 Sonnet specialists analyze and optionally compare, 1 synthesizer produces the final document. In --deepest mode: three-phase pipeline with atlas sketch and refinement."
allowed-tools: ["Agent", "Workflow", "Read", "Write", "Bash", "Glob", "Grep"]
argument-hint: "<repo-path> [--compare <project-path>] [--code-compare <peer-target> --axes <axis-list>] [--survey] [--deeper] [--deepest] [--scout-model {haiku|sonnet}]"
---

# Deep Research — Pipeline B (Repo Research) Chatty-Workflow Driver

The EM scopes the repository, writes `{scratch-dir}/scope.md`, fires ONE background `Workflow` whose script runs the stages in order, and is **freed**. The workflow runs autonomously:
- **Haiku scouts** (2) — inventory all files in their assigned chunks, build structured file maps
- **Sonnet specialists** (4) — start after the scout stage and its disk gate return (2 scouts on the Haiku tier, 4 on the Sonnet tier), then deep-read files, analyze, optionally compare, and exchange challenges through mailbox files
- **Synthesizer** (1, the overseer) — starts after the specialists' stage returns, then reads findings and writes final document(s)

Scouts produce the shared thoroughness artifact that Sonnets would naturally skim past. Specialists self-govern their timing (floor, diminishing returns, ceiling). The EM does not monitor. When the Workflow completes, the EM receives its task notification, carrying the synthesizer's return value, and does quick cleanup.

## Arguments

`$ARGUMENTS`:
- `<repo-path>` — path to the repository to research (required)
- `--compare <project-path>` — optional path to a project to compare against
- `--code-compare <peer-target> --axes <axis-list>` — routes to the single-agent Code-Comparison mode (see `## Mode Dispatch — --code-compare` below) instead of the Pipeline B scout→specialist→synthesizer workflow. Distinct from `--compare`: `--compare` runs the Pipeline B prose gap-analysis workflow; `--code-compare` dispatches one self-contained agent per (subject, peer) pair via fan-out and does NOT invoke the workflow at all — no scouts, no specialists, no synthesizer.
- `--survey` — dispatch a solo Opus agent to produce a holistic 20-30KB narrative overview before the workflow runs. Useful when the EM is cold on the repo. The survey becomes both a standalone deliverable and a specialist input artifact. Implied by `--deepest` unless the EM already has context.
- `--deeper` — generate a dependency-weighted repomap during scoping, giving specialists structural centrality rankings to prioritize deep-reads
- `--deepest` — all of `--deeper` and `--survey`, plus generate architecture atlas artifacts in two passes: a preliminary sketch from scout data (pre-specialist) and a refined atlas from the full research (post-synthesis). Three-phase pipeline.
- `--scout-model {haiku|sonnet}` — override the size-derived scout tier (Step 5 Phase A). Default is size-derived (Sonnet for large or high-volume repos, Haiku for small). The tier selects the dispatch vehicle, not a `model:` parameter — see Step 5 Phase A's tier table.

## Mode Dispatch — `--code-compare`

If `--code-compare <peer-target> --axes <axis-list>` is supplied, this run does NOT follow the
Workflow flow below (Steps 1-7.5) — skip straight to a single-agent dispatch:

1. Read the single-agent prompt template from
   `${CLAUDE_PLUGIN_ROOT}/pipelines/deep-research/code-comparison-agent-prompt-template.md`.
2. Fill in the bracketed fields (subject repo, peer target, axis list). **`[OUTPUT_PATH]` is
   bound, not an EM fill-in:** `<repo-root>/state/emissions/code-comparison/{run-id}.yaml`, where
   `<repo-root>` resolves via the running repo's own tree-root pointer (this repo's is `.content-root`;
   never `${CLAUDE_PLUGIN_ROOT}`, which names the plugin source tree, not `state/`'s parent) and
   `{run-id}` is generated fresh (`YYYY-MM-DD-HHhMM`, current timestamp) — Mode Dispatch skips
   Step 1, so this mode generates its own run-id rather than reusing one. Each repo writes its
   own records into its own tree — this is not a central directory shared across repos.
3. Dispatch one `Agent(...)` call per `(subject, peer)` pair (fan-out shape, NOT the Workflow) — no scouts, no specialists, no synthesizer.
4. Each agent emits structured comparison records per the schema at
   `${CLAUDE_PLUGIN_ROOT}/pipelines/deep-research/code-comparison-record-schema.md`, writing the
   output file itself.

Full mode description, architecture rationale, and record-schema detail:
`${CLAUDE_PLUGIN_ROOT}/pipelines/deep-research/PIPELINE.md` § Code-Comparison Mode.

## Step 1 — Setup

1. Parse arguments: extract repo path, optional comparison path, `--survey` flag, `--deeper` flag, and `--deepest` flag. **Note:** `--deepest` implies both `--deeper` and `--survey` — if `--deepest` is set, treat both as also set. However, the EM MAY skip the survey step if they already have sufficient context on the repo (e.g., it's the project's own repo, or a prior survey exists). State this judgment explicitly: "Skipping survey — I already have context on this repo from [reason]." **Survey caching:** If a prior survey exists at the output path and is less than 7 days old, the EM MAY reuse it instead of regenerating. State: "Reusing prior survey from [date] — [reason still valid]." **Also parse `--scout-model {haiku|sonnet}` if present** — it overrides the Step 5 Phase A size-derived scout-model default.
2. Verify the repo path exists and contains files. **Note:** the path may have been resolved from a repo-target name by the entry point (via `machine-local get repos.<name>`, `~/Documents/Code_Reference/<name>`, or an opt-in shallow clone); if a shallow clone was created by the entry point, record its path in `scope.md` under `## Clone Disposition` for explicit cleanup consideration — do NOT auto-delete; only a pipeline-created shallow clone is cleanup-eligible, and even then surface-don't-auto-rm.
3. Generate run ID: `YYYY-MM-DD-HHhMM` (current timestamp)
4. Generate topic slug from repo name (e.g., `onnxruntime`, `langchain`)
5. Record spawn timestamp: `date +%s` (Unix epoch seconds — the survey's `[SPAWN_TIMESTAMP]`; scouts, specialists, and later stages start their own clock)
6. Create working directory — **accept-if-passed:** if `{scratch-dir}` is already bound (supplied by `research.md` Step 0), skip the `mkdir` and use the supplied value; otherwise create it (`mkdir -p {run-dir}/workdir`).
   Set `{run-dir}` = `docs/research/{topic-slug}/{run-id}-{topic-slug}` (lowercase the run id) and `{scratch-dir}` = `{run-dir}/workdir`. Every durable path below lives inside `{run-dir}`.
7. Set output path: `{run-dir}/synthesis.md`.
8. Set advisory path: `{run-dir}/outputs/advisory.md`
9. If `--compare`: set gap analysis path: `{run-dir}/outputs/gap-analysis.md`
10. If `--deeper`: set repomap path: `{scratch-dir}/repomap.md`
11. If `--survey` or `--deepest`: set survey path: `{scratch-dir}/survey.md`; set survey output path: `{run-dir}/outputs/survey.md`
12. If `--deepest`: set atlas sketch (scratch) and refined-output (`{run-dir}/outputs/`) paths — see `${CLAUDE_PLUGIN_ROOT}/pipelines/deep-research/repo-research-internals.md` § Atlas Path Conventions for the 3 sketch + 4 final artifact paths.
13. Set claims path: `{run-dir}/outputs/synthesis.claims.json` — durable queryable index of per-specialist claim records merged by the synthesizer. A requested output path overrides steps 7-13: every durable path derives from it, never from `docs/research/`.

Announce: "Running Pipeline B (repo research, chatty Workflow{', deepest mode' if --deepest}{', deeper mode' if --deeper and not --deepest}{', survey mode' if --survey and not --deepest}{', comparison mode' if --compare}) on {repo-path}."

## Step 2 — Holistic Survey (only if `--survey`)

If `--survey` is set and the EM judges a holistic overview is warranted:

1. **Read the survey prompt template** from:
   `${CLAUDE_PLUGIN_ROOT}/pipelines/deep-research/repo-survey-prompt-template.md`

2. **Fill in template fields:**
   - `[REPO_NAME]`, `[REPO_PATH]`, `[DATE]`
   - `[SCRATCH_DIR]` → scratch directory path
   - `[SPAWN_TIMESTAMP]` → current `date +%s`
   - If `--compare`: `[COMPARE_PROJECT_NAME]`, `[COMPARE_PROJECT_PATH]`

3. **Dispatch the survey agent:**
   ```
   Agent(
     model: "mistral-large-4",
     prompt: <filled survey prompt>
   )
   ```
   This is a regular subagent, dispatched before the Workflow. 30-minute ceiling.

4. **Read the survey** at `{scratch-dir}/survey.md`

5. **Decision gate — present to PM:**
   > "Survey complete — [brief 2-3 sentence summary of key findings]. Two options:
   > 1. **Survey is sufficient** — we have the overview we need. I'll save this as the deliverable.
   > 2. **Proceed with the research workflow** — use this survey as specialist context and go deep.
   > Which approach?"

6. **If PM chooses option 1:**
   - Copy survey to output path: `cp {scratch-dir}/survey.md {survey-output-path}`
   - Commit and present to PM. Pipeline ends here.

7. **If PM chooses option 2:** Proceed to Step 3 (Orient and Scope). The survey is saved
   and will be passed to specialists as context.

## Step 3 — Orient and Scope Repository (EM Direct)

Orientation and scoping are the manifest's `scope` stage: `repo-scope-prompt-template.md` writes `{scratch-dir}/scope.md`, the brief every later stage reads (repomap generation: `repo-research-internals.md` § Phase 1.5).

## Step 4 — Stage Order and Mailboxes

The run is ONE background `Workflow` the engine emits from `repo.manifest.yaml` (Step 5); the EM never writes the script. Doctrine: `coordinator/docs/wiki/dispatching-parallel-agents/chatty-workflows.md`.

- **Ordering replaces `blockedBy`.** Stage N+1 starts when stage N's `agent()` calls return (`await`, or `parallel()` for a fan-out). Nothing else gates a stage.
- **No `SendMessage`** — between agents or to the EM. Peers exchange findings through mailbox files, `{scratch-dir}/mail/<role>.jsonl`. A line is `{"from": "<role>", "text": "..."}`; to message peer X, append to X's file. A reader appends `{"read": true}` after reading its file; it has unread mail when lines follow its last read marker. Roles: `scout-1`/`scout-2` (Haiku tier) or `scout-a`…`scout-d` (Sonnet tier), `specialist-a`…`specialist-d`, `sweep`, `synthesizer`.
- **Challenge and relay rounds are continuation rounds.** Round 1: specialists write their outputs, append challenges to peers' mailboxes, and return. Round 2, after all of round 1 returns: the script probes the mailboxes and dispatches a fresh continuation agent for each specialist with unread mail. A wake is a dispatch, never a resume (`wake_mechanism: continuation`, harness 2.1.308: `docs/research/spikes/2026-10-22-returned-workflow-agent-resume-reprobe/verdict.md`). One rebuttal round by default.
- **The synthesizer is the overseer** — the only agent whose return value reaches the EM. Workers return a one-line pointer to the script and never address the EM.
- Model tiers are set per stage in `repo.manifest.yaml`; every disk check is an `agent()` call, because the script has no filesystem access.

## Step 5 — Fire the Workflow

Set the brief parameters (Phases A–D below), then emit and fire. Stage order is fixed by the manifest: scouts → gate → [atlas sketch] → specialists → rebuttal → [sweep] → synthesizer (→ relay → pass 2).

Resolve `emit-dispatch-workflow` per `${CLAUDE_PLUGIN_ROOT}/snippets/resolve-coordinator-bin.md` and run:

```bash
"${COORDINATOR_SETTINGS_HOME:-$HOME/.agent-coordinator-settings}/bin/emit-dispatch-workflow" --pipeline repo --brief {scratch-dir}/scope.md --subjects {repo-name} --list chunks=A,B,C,D --list haiku_scouts=1,2 --flag deepest=BOOL --flag compare=BOOL --flag sonnet_scouts=BOOL --scratch-dir {scratch-dir} --out {scratch-dir}/workflow.mjs
```

Each `BOOL` is `true` or `false`.

`--brief` is the path of `scope.md` (a missing file is refused). `--list chunks` and the three `--flag`s come from Step 3 and Phase A; the Sonnet tier still takes `--list chunks=A,B,C,D` and `sonnet_scouts=true`. Fire the printed `Workflow({ scriptPath: ... })` line as a background `Workflow` (`run_in_background: true`). Never hand-write the script: the engine writes the receipt the Workflow hook checks, and re-running emit rewrites both.

The stage templates are filled by the engine from `repo.manifest.yaml`, not by the EM: the EM's whole contribution is `scope.md` (Step 3). A specialist's role is `specialist-{letter, lowercase}`, its peers are the other rows of the Chunks table, and the synthesizer's mailbox is `synthesizer`. The mailbox protocol text lives in each template that uses it.

### Phase A: Scouts

#### Scouts (model scales with repo size)

**Scout model selection — the tier picks the VEHICLE, not a `model:` parameter.** `coordinator:repo-scout` pins `model: zai-glm-5-3` and the engine-plane guard `enforce_agent_model_pin` hard-rejects any dispatch that passes `model:` alongside it. **Never pass `model:` to `coordinator:repo-scout`** — the dispatch is refused outright, and it is refused identically on the Step 5.5 recovery path, when a failed run can least afford it. Scaling up means dispatching a *different agent* carrying the same scout template — the manifest's `scout-haiku` and `scout-sonnet` stages, selected by the `sonnet_scouts` flag:

| Tier | Manifest stage | Ceiling |
|------|----------------|---------|
| Haiku (default) | `scout-haiku`: `coordinator:repo-scout`, **no `model`**; scout keys `1` and `2` | 5 min |
| Sonnet (escalated) | `scout-sonnet`: `general-purpose`, `model: zai-glm-5-3`; scout keys `A`…`D` | 8–12 min |

Haiku scouts reliably inventory small chunks but fail at large scope — silently, and with confabulated DONE messages (empirically 2/2 Haiku scouts failed on a ~2500-file repo at ~250 files/chunk, 2026-06-27; see Step 5.5). Derive the tier from the Step 3 estimates:

- **`--scout-model {haiku|sonnet}` override (parsed in Step 1) wins if present.** State it: "Scout tier forced to {tier} via --scout-model." If `--scout-model sonnet` forces the Sonnet tier on a small repo, use the Haiku-tier ceiling (5 min) and set `Large-chunk breadth: false` in the brief — the tier is the override, not the chunk size.
- **Else default by size:** **Sonnet tier** if the repo exceeds **~1000 files total**, OR any single scout's combined chunk load exceeds **~150 files**, OR any single scout's combined chunk load exceeds **~1.5MB of source**; **Haiku tier** otherwise.
- **File count is a weak proxy for scout load — check volume too.** A 216-file repo whose single largest file is 6,000+ lines and holds a third of its source loads a scout harder than a 900-file repo of small modules. Get both numbers during Step 3 orientation (`find {repo-path} -type f -name '*.{ext}' | wc -l` and `du -sh` over the chunk's directories) and escalate on whichever crosses first.
- State the derivation: "Repo ~{N} files / ~{S}MB, max scout load ~{M} files (~{V}MB) → scouts run on the {tier} tier."

**Ceiling scales too.** The 5-minute scout ceiling is unachievable at ~250 files/chunk even for a non-hallucinating scout. Set the brief's `Scout ceiling (minutes)` to **5** for Haiku-tier small chunks, **8–12** for Sonnet-tier large chunks (within 8–12: ~8 min for ~100–150 files/chunk, ~10 for ~150–200, ~12 for 200+). AND for large (Sonnet-tier) chunks set `Large-chunk breadth: true` so the scout prioritizes record/contract-bearing files (schemas, public APIs, entry points) with full entries and inventories the rest by signature — breadth over exhaustive deep-read.

The scout template is `${CLAUDE_PLUGIN_ROOT}/pipelines/deep-research/repo-scout-prompt-template.md`. Its chunk assignment follows the tier (Step 3 item 7) and comes from the brief's Chunks table: on the Haiku tier set the Scout column to `1` (chunks A+B) and `2` (chunks C+D), and the scouts take Variant A; on the Sonnet tier the Scout column is the chunk letter, one chunk each, the scouts take Variant B, and the `sonnet_scouts` flag is true. The template picks its variant from the scout key (number: A, letter: B). A Sonnet-tier scout carrying Variant A is the documented refusal case. The Step 5.5 recovery re-runs failed chunks through the same template with a chunk-letter key, so it takes Variant B.

#### Synthesizer — the overseer

The synthesizer template is `${CLAUDE_PLUGIN_ROOT}/pipelines/deep-research/repo-synthesizer-prompt-template.md`. It reads the brief's `Repository`, `Output path`, `Advisory path`, `Claims path`, `Gap analysis path` and `Comparison` fields, so those must be set in Step 3. Its fidelity-relay passes are selected by the brief's `Deepest mode` field and by whether the specialists' relay lines are in the synthesizer mailbox; nothing is dropped by hand.

The synthesizer runs as `{ agentType: 'coordinator:research-synthesizer', model: 'mistral-large-4' }`. Its return value is the run's completion message to the EM.

### Phase B: Atlas Sketch (only if `--deepest`)

**If NOT `--deepest`:** Skip this phase.

**If `--deepest`:** The stage starts after the Step 5.5 gate (and any recovery) returns — the script's ordering is the wait. It dispatches a Haiku atlas-sketch agent (`coordinator:repo-scout`, `model: 'zai-glm-5-3'`) using `pipelines/repo-atlas-sketch-prompt-template.md`; the prompt requires it to verify the 3 sketch artifacts exist in `{scratch-dir}/` before returning. On failure the script logs and the specialists fall back to `--deeper` mode (repomap only).

The sketch reads the brief's Chunks table (the System and Description columns) and `Repomap` field. **Verification details:** see `${CLAUDE_PLUGIN_ROOT}/pipelines/deep-research/repo-research-internals.md` § Phase B.

### Phase C: Spawn Specialists

The specialist template is `${CLAUDE_PLUGIN_ROOT}/pipelines/deep-research/repo-specialist-prompt-template.md`, one specialist per chunk. Every parameter it needs is a brief field, set in Step 3:
- The chunk's description, directories and `Est. Files` (from the scoping survey) in the Chunks table; peers are the other rows
- `Min minutes`, `Max minutes`, `Min deep-read files` — from PM timing preferences (or defaults: 5 min, 15 min, 3 files)
- `Comparison` — the project name and path when `--compare`, else "none"
- `Repomap` — a path only when `--deeper` generated one (not skipped)
- `Deepest mode` — true only on `--deepest`; the specialist reads the atlas sketch files if they exist
- `Survey` — true only when a survey was produced, and `{scratch-dir}/survey.md` exists

All four run in one fan-out as `{ agentType: 'coordinator:repo-specialist', model: 'zai-glm-5-3' }`. Specialists start their own clock, so the EM's Step 1 timestamp does not apply to them.

## Step 5.5 — Scout Completion Gate (hard, disk-first)

The Workflow script runs the disk-first scout gate itself, after every scout returns and before the atlas sketch or specialists; the EM does not run or read it.

## Step 5.7 — Comparison-Target Sweep (only if `--compare`)

The Workflow script runs the comparison-target sweep itself before synthesis; the EM does not run or read it.

## Step 6 — EM Is Freed

After firing the Workflow, announce:

**If `--deepest`:**
> "Research workflow running in the background on '{repo-name}': scouts → atlas sketch → 4 specialists (rebuttal round) → synthesizer with fidelity relay. Specialists analyze {MIN_MINUTES}-{MAX_MINUTES} min ({MIN_SOURCES}-file minimum). I'm available for other work — I'll be notified when the workflow completes."

**Otherwise:**
> "Research workflow running in the background on '{repo-name}': {2 or 4} scouts → 4 specialists (rebuttal round) → synthesizer. Scouts inventory files (~5 min), then specialists analyze {MIN_MINUTES}-{MAX_MINUTES} min ({MIN_SOURCES}-file minimum). I'm available for other work — I'll be notified when the workflow completes."

**You are now free to continue the conversation with the PM.** Do not poll, do not monitor, do not message workflow agents. The script handles everything; completion is the Workflow's task notification.

## Step 6.5 — Before Treating the Synthesizer as Stalled

If a check-in (PM question, unrelated notification) finds the Workflow still running long in its synthesis stage, a long silent run is not evidence of a stall — Phase 1's adversarial coverage
read (`agents/research-synthesizer.md` § Phase 1) can run long over large specialist
outputs before anything is written to disk.

**Before writing any EM self-synth fallback** (assembling the document yourself from raw
specialist outputs), disk-check the canonical output path first: Read `{output-path}` and
`{scratch-dir}/synthesis.md`, and note whether each exists and how long it is.

**A Workflow that ended without a synthesis, or a synthesis stage with zero output past a generous read window, is the redispatch
signal.** A self-synth on a slow stage alone overwrites an in-progress synthesis.

## Step 7 — On Completion Notification

Follow the [completion procedure](repo-driver-stage-receipts.md#step-7--on-completion-notification) to check the synthesis, consume the coverage audit and emit the durable claims pair. Apply overlay and third-party checks only where applicable; with an overlay, run `research-rules-gate.py brief --stage synthesizer --brief {scratch-dir}/scope.md` and send each fill request to the printed `owner_repo`'s EM (step 4.3). Deepest runs continue to Step 7.5 for atlas refinement.

## Step 7.5 — Atlas Refinement (only if `--deepest`)

**Phase 3:** After the Workflow completes and the assessment is verified, dispatch a Sonnet subagent to refine the preliminary atlas using specialist analysis and synthesis findings, producing the 4th artifact (architecture summary) which requires specialist data. Use `${CLAUDE_PLUGIN_ROOT}/pipelines/deep-research/repo-atlas-prompt-template.md`. Verify all 4 artifacts (`atlas-file-index.md`, `atlas-system-map.md`, `atlas-connectivity-matrix.md`, `atlas-architecture-summary.md`) exist and have substantive content; on success, copy from scratch to the `{run-dir}/outputs/` paths set in Step 1; on failure, note to PM and proceed (atlas is additive). Return to Step 7 item 9 (Commit).

**Note on the copy step:** The atlas-refinement step copies artifacts from `{run-dir}/workdir` into `{run-dir}/outputs/` (using `cp`); both paths sit inside the one run dir, so no cross-filesystem guard applies.

**Template fields, dispatch syntax, copy commands:** see `${CLAUDE_PLUGIN_ROOT}/pipelines/deep-research/repo-research-internals.md` § Step 7.5.

## Error Handling

See `${CLAUDE_PLUGIN_ROOT}/pipelines/deep-research/repo-research-internals.md` § Error Handling Matrix for the full failure-mode → action table (survey/scout/atlas-sketch/specialist/synthesizer/atlas-refinement failures).
